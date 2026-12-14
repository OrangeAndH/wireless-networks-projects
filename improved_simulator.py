"""Improved Underwater Grayhole Simulation. Run with Python 3.10 or newer."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from itertools import product
from pathlib import Path
from statistics import mean, median

ROUND_MINUTES = 30
MIN_WINDOWS = 20
CONFIRM_ROUNDS = 2
LAYERS = (("R1", "R2"), ("R3", "R4"), ("R5", "R6"), ("R7", "R8"))
RELAYS = tuple(relay for pair in LAYERS for relay in pair)
POSITIONS = {
    "Source": (0, 440), "R1": (-40, 345), "R2": (65, 345),
    "R3": (-55, 245), "R4": (55, 245),
    "R5": (-60, 145), "R6": (50, 145),
    "R7": (-50, 65), "R8": (60, 65), "Sink": (0, 0),
}
PRIMARY = tuple(pair[0] for pair in LAYERS)
BACKUPS = tuple(path for path in product(*LAYERS) if path != PRIMARY)
TEST_RELAY = "R3"


@dataclass(frozen=True)
class Scenario:
    name: str
    blocks: tuple[float, float, float]
    drop_probability: float = 0.0
    silent_reporter: str | None = None


CALM = (0.07, 0.05, 0.03)
BUSY = (0.24, 0.16, 0.10)
SCENARIOS = (
    Scenario("Calm, all honest", CALM),
    Scenario("Busy, all honest", BUSY),
    Scenario("Busy, R3 drops 30%", BUSY, 0.30),
    Scenario("Busy, R3 drops 50%", BUSY, 0.50),
    Scenario("Busy, honest R3 sends no reports", BUSY, silent_reporter="R3"),
    Scenario("Busy, R3 drops 50% and sends no reports", BUSY, 0.50, "R3"),
)


@dataclass(frozen=True)
class Method:
    name: str
    label: str
    threshold: float | None
    channel: bool = False
    filter_blocked: bool = False


METHODS = (
    Method("static", "Static routing", None),
    Method("fixed", "Fixed watchdog (0.70)", 0.70),
    Method("channel", "Channel only (0.60)", 0.60, channel=True),
    Method("proposed", "Proposed (0.60)", 0.60, channel=True, filter_blocked=True),
    Method("sensitivity", "Proposed (0.80)", 0.80, channel=True, filter_blocked=True),
)

LINK_SUCCESS = {
    (origin, destination): 0.98 * math.exp(-math.dist(POSITIONS[origin], POSITIONS[destination]) / 1600)
    for origins, destinations in zip((("Source",), *LAYERS), (*LAYERS, ("Sink",)))
    for origin in origins for destination in destinations
}


def nominal_route(slot: int) -> tuple[str, ...]:
    if slot % 10 < 7:
        return PRIMARY
    backup_index = (slot // 10 * 3 + slot % 10 - 7) % len(BACKUPS)
    return BACKUPS[backup_index]


def avoid_suspects(path, suspects):
    return tuple(
        next((candidate for candidate in pair if candidate not in suspects), relay)
        if relay in suspects else relay
        for relay, pair in zip(path, LAYERS)
    )


def traffic(seed: int, rounds: int, packets: int):
    rng = random.Random(seed)
    for _ in range(rounds):
        # One receipt, omission, listening-state, and overhearing draw per relay.
        # A final independent draw is for receipt at the surface sink.
        yield [tuple(rng.random() for _ in range(4 * len(LAYERS) + 1))
               for _ in range(packets)]


@dataclass
class Observation:
    accepted: int = 0
    tx_busy: int = 0
    overlap: int = 0
    receiver_fault: int = 0
    observable: int = 0
    heard: int = 0

    def record(self, draw, limits, forwarded, overhear, probability):
        self.accepted += 1
        tx, overlap, fault = limits
        if draw < tx:
            self.tx_busy += 1
        elif draw < overlap:
            self.overlap += 1
        elif draw < fault:
            self.receiver_fault += 1
        else:
            self.observable += 1
            self.heard += forwarded and overhear < probability


@dataclass
class Sink:
    method: Method
    streak: Counter = field(default_factory=Counter)
    suspects: dict = field(default_factory=dict)

    def evaluate(self, relay, reports, minute):
        used = heard = 0
        expected = 0.0
        for monitor, observation in reports:
            eligible = observation.observable if self.method.filter_blocked else observation.accepted
            used += eligible
            heard += observation.heard
            probability = LINK_SUCCESS[monitor, relay] if self.method.channel else 1.0
            expected += eligible * probability

        threshold = self.method.threshold
        trust = heard / expected if threshold is not None and used >= MIN_WINDOWS else None
        flagged = trust is not None and trust < threshold
        self.streak[relay] = self.streak[relay] + 1 if flagged else 0
        estimate = max(0, 1 - trust) * 100 if trust is not None else None
        confirmed = self.streak[relay] == CONFIRM_ROUNDS and relay not in self.suspects
        if confirmed:
            self.suspects[relay] = {
                "relay": relay, "confirmed_minute": minute, "trust": trust,
                "estimated_drop_pct": estimate,
            }
        return {"reporting_monitors": ",".join(monitor for monitor, _ in reports),
                "used_windows": used, "heard": heard, "expected_heard": expected,
                "trust": trust, "flag_streak": self.streak[relay],
                "confirmed_this_round": confirmed, "listed": relay in self.suspects}

    def ranked(self):
        return sorted(self.suspects.values(), key=lambda item: (
            -item["estimated_drop_pct"], item["confirmed_minute"], item["relay"]))


def simulate(scenario, method, batches, detailed=False):
    sink = Sink(method)
    totals = Counter()
    reports, trust_rows, routes = [], [], []
    tx, overlap, fault = scenario.blocks
    limits = (tx, tx + overlap, tx + overlap + fault)
    for step, batch in enumerate(batches, 1):
        minute = step * ROUND_MINUTES
        observations = defaultdict(Observation)
        round_stats = Counter()
        assigned = Counter()
        paths = {path: avoid_suspects(path, sink.suspects) for path in (PRIMARY, *BACKUPS)}
        for slot, draws in enumerate(batch):
            original = nominal_route(slot)
            path = paths[original]
            round_stats["sent"] += 1
            round_stats["diverted"] += path != original
            observer = "Source"
            for layer, relay in enumerate(path):
                assigned[relay] += 1
                idx = 4 * layer
                probability = LINK_SUCCESS[observer, relay]
                if draws[idx] >= probability:
                    round_stats["acoustic_loss"] += 1
                    break
                omitted = relay == TEST_RELAY and draws[idx + 1] < scenario.drop_probability
                observations[observer, relay].record(
                    draws[idx + 2], limits, not omitted, draws[idx + 3], probability)
                if omitted:
                    round_stats["relay_omission"] += 1
                    break
                observer = relay
            else:
                key = "delivered" if draws[-1] < LINK_SUCCESS[observer, "Sink"] else "acoustic_loss"
                round_stats[key] += 1

        # A relay's own reports evaluate its NEXT relay. A missing outgoing
        # report leaves any independent incoming observations about it intact.
        by_relay = defaultdict(list)
        for (monitor, relay), observation in sorted(observations.items()):
            arrived = monitor != scenario.silent_reporter
            if arrived:
                by_relay[relay].append((monitor, observation))
            if detailed:
                reports.append({"round": step, "minute": minute, "monitor": monitor, "relay": relay,
                                "report_arrived": arrived, **asdict(observation)})
        for relay in RELAYS:
            evidence = sink.evaluate(relay, by_relay[relay], minute)
            if detailed:
                trust_rows.append({"round": step, "minute": minute, "relay": relay, **evidence})
                routes.append({"round": step, "minute": minute, "relay": relay,
                               "hop_attempts": assigned[relay]})
        totals.update(round_stats)

    threat = scenario.drop_probability > 0
    arrival = sink.suspects.get(TEST_RELAY) if threat else None
    stats = {key: totals[key] for key in ("sent", "delivered", "acoustic_loss", "relay_omission", "diverted")}
    stats.update(
        pdr_pct=100 * totals["delivered"] / totals["sent"],
        detected=bool(arrival) if threat else None,
        detection_min=arrival["confirmed_minute"] if arrival else None,
        false_alerts=len(sink.suspects) - bool(arrival),
        honest_relays=len(RELAYS) - threat,
    )
    return stats, reports, trust_rows, routes, sink.ranked()


def write_csv(path, rows, fieldnames=None):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames or rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def summarize(trials):
    first = trials[0]
    detections = [row["detection_min"] for row in trials if row["detected"]]
    false_alerts = sum(row["false_alerts"] for row in trials)
    honest = sum(row["honest_relays"] for row in trials)
    return {
        "scenario": first["scenario"], "method": first["method"], "runs": len(trials),
        "detections": len(detections) if first["detected"] is not None else None,
        "median_detection_min": median(detections) if detections else None,
        "false_alerts": false_alerts, "honest_relay_instances": honest,
        "false_positive_pct": 100 * false_alerts / honest,
        "mean_pdr_pct": mean(row["pdr_pct"] for row in trials),
        "gain_over_static_pp": mean(row["gain_over_static_pp"] for row in trials),
    }


def experiment(output, seed, n_trials, rounds, packets):
    output.mkdir(parents=True, exist_ok=True)
    results = defaultdict(list)
    first_reports, first_trust, first_routes, suspects = [], [], [], []
    for run_seed in range(seed, seed + n_trials):
        batches = list(traffic(run_seed, rounds, packets))
        for scenario in SCENARIOS:
            for method in METHODS:
                result, reports, trust, routes, ranking = simulate(
                    scenario, method, batches, detailed=run_seed == seed)
                if method.name == "static":
                    static_pdr = result["pdr_pct"]
                tags = {"seed": run_seed, "scenario": scenario.name, "method": method.name}
                result["gain_over_static_pp"] = result["pdr_pct"] - static_pdr
                results[scenario.name, method.name].append({**tags, **result})
                if run_seed == seed:
                    first_reports.extend({**tags, **row} for row in reports)
                    first_trust.extend({**tags, **row} for row in trust)
                    first_routes.extend({**tags, **row} for row in routes)
                    suspects.extend({**tags, "rank": rank, **row} for rank, row in enumerate(ranking, 1))
    summary = [summarize(group) for group in results.values()]
    write_csv(output / "summary.csv", summary)
    write_csv(output / "trials.csv", [row for group in results.values() for row in group])
    write_csv(output / "monitor_reports.csv", first_reports, (
        "seed", "scenario", "method", "round", "minute", "monitor", "relay", "report_arrived",
        "accepted", "tx_busy", "overlap", "receiver_fault", "observable", "heard"))
    write_csv(output / "relay_rounds.csv", first_trust)
    write_csv(output / "routes_by_round.csv", first_routes)
    (output / "ranked_suspects.json").write_text(json.dumps(suspects, indent=2), encoding="utf-8")
    setup = {"seed": seed, "runs": n_trials, "rounds": rounds, "round_minutes": ROUND_MINUTES,
             "packets_per_round": packets, "nodes": POSITIONS, "layers": LAYERS,
             "min_windows": MIN_WINDOWS, "confirmation_rounds": CONFIRM_ROUNDS,
             "scenarios": [asdict(item) for item in SCENARIOS],
             "methods": [asdict(item) for item in METHODS]}
    (output / "settings.json").write_text(json.dumps(setup, indent=2), encoding="utf-8")
    from report import write_report

    write_report(output, setup, summary, first_reports, first_trust)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--trials", type=int, default=40)
    parser.add_argument("--rounds", type=int, default=12)
    parser.add_argument("--packets", type=int, default=240)
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "results")
    args = parser.parse_args()
    if min(args.trials, args.rounds, args.packets) < 1:
        parser.error("trials, rounds and packets must all be positive")
    experiment(args.output, args.seed, args.trials, args.rounds, args.packets)
    print(f"Completed {args.trials} seeds x {len(SCENARIOS)} scenarios x {len(METHODS)} methods.")
    print(f"Open {args.output.resolve() / 'report.html'}")


if __name__ == "__main__":
    main()
