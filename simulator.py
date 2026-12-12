"""Packet-level simulation of observability-aware underwater relay monitoring."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import mean, median, stdev
from typing import NamedTuple

ROUND_MINUTES = 30
REQUIRED_ROUNDS = 2
MIN_WINDOWS = 20
NODES = {
    "Sink": (450, 0),
    "S1": (195, 390), "S2": (705, 390),
    "R1": (210, 165), "R2": (75, 235), "R3": (350, 250),
    "R4": (690, 165), "R5": (825, 235), "R6": (550, 250),
}
ROUTES = {"S1": ("R1", "R2", "R3"), "S2": ("R4", "R5", "R6")}
RELAYS = tuple(relay for routes in ROUTES.values() for relay in routes)
ROUTE_SHARE = (0.75, 0.15, 0.10)
CALM = (0.07, 0.05, 0.03)  # Half-duplex, detected overlap, known receiver fault
BUSY = (0.24, 0.16, 0.10)


@dataclass(frozen=True)
class Scenario:
    name: str
    monitor_blocks: tuple[float, float, float]
    r1_drop: float = 0.0


SCENARIOS = (
    Scenario("Calm / all honest", CALM),
    Scenario("Busy / all honest", BUSY),
    Scenario("Busy / R1 drops 30%", BUSY, 0.30),
    Scenario("Busy / R1 drops 50%", BUSY, 0.50),
)


@dataclass(frozen=True)
class Method:
    name: str
    label: str
    threshold: float | None
    channel_correction: bool = False
    filter_blocked: bool = False


METHODS = (
    Method("static", "Static routing", None),
    Method("fixed", "Fixed watchdog (0.70)", 0.70),
    Method("channel", "Channel only (0.60)", 0.60, channel_correction=True),
    Method("proposed", "Proposed (0.60)", 0.60, channel_correction=True, filter_blocked=True),
    Method("sensitivity", "Proposed (0.80)", 0.80, channel_correction=True, filter_blocked=True),
)


def link_reception(a: str, b: str) -> float:
    """Synthetic success model for a clear acoustic window."""
    distance_m = math.dist(NODES[a], NODES[b])
    return 0.98 * math.exp(-distance_m / 1600)


class PacketDraws(NamedTuple):
    upstream: float
    relay: float
    listen: float
    overhear: float
    downstream: float


def traffic(seed: int, rounds: int, per_source: int):
    """Give each method identical packet-level random inputs for paired comparisons."""
    rng = random.Random(seed)
    for _ in range(rounds):
        yield {
            source: [PacketDraws(*(rng.random() for _ in range(5))) for _ in range(per_source)]
            for source in ROUTES
        }


def planned_route(slot: int) -> int:
    # Spread the 20-packet allocation cycle over the round.
    position = (slot * 7 % 20) / 20
    if position < ROUTE_SHARE[0]:
        return 0
    if position < sum(ROUTE_SHARE[:2]):
        return 1
    return 2


def choose_routes(candidates, suspects, data_success):
    preferred = [relay for relay in candidates if relay not in suspects]
    if not preferred:
        return candidates
    fallback = max(preferred, key=data_success.__getitem__)
    return tuple(relay if relay in preferred else fallback for relay in candidates)


def monitor_state(draw: float, blocks: tuple[float, float, float]) -> str:
    """Window diagnostics exist independently of any verdict or overheard packet."""
    limit = 0.0
    for name, probability in zip(("tx_busy", "overlap", "receiver_fault"), blocks):
        limit += probability
        if draw < limit:
            return name
    return "observable"


@dataclass
class Evidence:
    accepted: int = 0
    tx_busy: int = 0
    overlap: int = 0
    receiver_fault: int = 0
    observable: int = 0
    heard: int = 0

    def record(self, state: str, heard: bool):
        self.accepted += 1
        setattr(self, state, getattr(self, state) + 1)
        self.heard += heard

    def evaluate(self, method: Method, listen_probability: float):
        samples = self.observable if method.filter_blocked else self.accepted
        expectation = samples * (listen_probability if method.channel_correction else 1)
        if method.threshold is None or samples < MIN_WINDOWS:
            return samples, expectation, None
        return samples, expectation, self.heard / expectation


def estimated_drop(trust: float) -> float:
    # Raw trust may exceed 1 in a short round. A displayed drop fraction cannot.
    return 100 * max(0.0, 1.0 - trust)


class SinkDetector:
    def __init__(self, method: Method):
        self.method = method
        self.streaks = dict.fromkeys(RELAYS, 0)
        self.suspects: dict[str, dict] = {}

    def update(self, relay: str, trust: float | None, minute: int):
        flagged = trust is not None and self.method.threshold is not None and trust < self.method.threshold
        self.streaks[relay] = self.streaks[relay] + 1 if flagged else 0
        confirmed = self.streaks[relay] == REQUIRED_ROUNDS and relay not in self.suspects
        if confirmed:
            self.suspects[relay] = {
                "relay": relay, "confirmed_minute": minute,
                "trust_at_confirmation": trust, "estimated_drop_pct": estimated_drop(trust),
            }
        return flagged, confirmed

    def ranked_suspects(self):
        return sorted(self.suspects.values(), key=lambda row: (
            -row["estimated_drop_pct"], row["confirmed_minute"], row["relay"]
        ))


def simulate(scenario: Scenario, method: Method, packet_rounds, keep_detail=False):
    detector = SinkDetector(method)
    total = Counter()
    evidence_rows, route_rows, round_rows = [], [], []
    listen = {relay: link_reception(relay, source)
              for source, relays in ROUTES.items() for relay in relays}
    downstream = {relay: link_reception(relay, "Sink") for relay in RELAYS}
    data_success = {relay: listen[relay] * downstream[relay] for relay in RELAYS}

    for number, batch in enumerate(packet_rounds, start=1):
        minute = number * ROUND_MINUTES
        evidence = {relay: Evidence() for relay in RELAYS}
        round_stats = Counter()
        route_count = Counter()
        for source, candidates in ROUTES.items():
            selected = choose_routes(candidates, detector.suspects, data_success)
            for slot, draws in enumerate(batch[source]):
                index = planned_route(slot)
                relay = selected[index]
                round_stats["sent"] += 1
                round_stats["diverted"] += relay != candidates[index]
                route_count[source, relay] += 1
                if draws.upstream >= listen[relay]:
                    round_stats["upstream_loss"] += 1
                    continue

                # R1's forwarding fraction is synthetic ground truth used only
                # by the packet generator and the metric calculation.
                omitted = relay == "R1" and draws.relay < scenario.r1_drop
                state = monitor_state(draws.listen, scenario.monitor_blocks)
                heard = not omitted and state == "observable" and draws.overhear < listen[relay]
                evidence[relay].record(state, heard)
                if omitted:
                    round_stats["relay_omission"] += 1
                elif draws.downstream >= downstream[relay]:
                    round_stats["downstream_loss"] += 1
                else:
                    round_stats["delivered"] += 1

        # Each source's evidence report arrives at the surface sink at round end.
        # Updates affect only the following round's routing.
        for relay, report in evidence.items():
            samples, expected, trust = report.evaluate(method, listen[relay])
            flagged, confirmed = detector.update(relay, trust, minute)
            if keep_detail:
                evidence_rows.append({
                    "round": number, "minute": minute, "relay": relay, **asdict(report),
                    "used_windows": samples, "expected_heard": expected, "trust": trust,
                    "estimated_drop_pct": None if trust is None else estimated_drop(trust),
                    "flagged": flagged, "streak": detector.streaks[relay],
                    "new_suspect": confirmed, "on_suspect_list": relay in detector.suspects,
                })
        if keep_detail:
            for source, candidates in ROUTES.items():
                for relay in candidates:
                    route_rows.append({"round": number, "minute": minute, "source": source,
                                       "relay": relay, "routed": route_count[source, relay]})
            round_rows.append({"round": number, "minute": minute, **{
                key: round_stats[key] for key in ("sent", "delivered", "upstream_loss",
                                                 "relay_omission", "downstream_loss", "diverted")
            }})
        total.update(round_stats)

    ranked = detector.ranked_suspects()
    true_alert = detector.suspects.get("R1") if scenario.r1_drop else None
    honest_count = len(RELAYS) - bool(scenario.r1_drop)
    false_alerts = len(ranked) - bool(true_alert)
    result = {
        "sent": total["sent"], "delivered": total["delivered"],
        "upstream_loss": total["upstream_loss"], "downstream_loss": total["downstream_loss"],
        "relay_omission": total["relay_omission"], "diverted": total["diverted"],
        "pdr_pct": 100 * total["delivered"] / total["sent"],
        "detected": bool(true_alert) if scenario.r1_drop else None,
        "detection_min": true_alert["confirmed_minute"] if true_alert else None,
        "false_alerts": false_alerts, "honest_relays": honest_count,
    }
    return result, evidence_rows, route_rows, round_rows, ranked if keep_detail else []


def wilson(hits, trials):
    proportion = hits / trials
    z = 1.96
    variance = proportion * (1 - proportion) / trials + z**2 / (4 * trials**2)
    center = proportion + z**2 / (2 * trials)
    scale = 1 + z**2 / trials
    return tuple(max(0, min(100, 100 * (center + sign * z * math.sqrt(variance)) / scale))
                 for sign in (-1, 1))


def summarize(rows):
    first = rows[0]
    detections = [row["detection_min"] for row in rows if row["detected"]]
    tested_attack = first["detected"] is not None
    trials = len(rows)
    false_alerts = sum(row["false_alerts"] for row in rows)
    low, high = wilson(len(detections), trials) if tested_attack else (None, None)
    delivery = [row["pdr_pct"] for row in rows]
    gains = [row["gain_over_static_pp"] for row in rows]
    return {
        "scenario": first["scenario"], "method": first["method"], "trials": trials,
        "detections": len(detections) if tested_attack else None,
        "detection_pct": 100 * len(detections) / trials if tested_attack else None,
        "detection_ci_low_pct": low, "detection_ci_high_pct": high,
        "median_detection_min": median(detections) if detections else None,
        "false_alerts_per_run": false_alerts / trials,
        "false_positive_pct": 100 * false_alerts / sum(row["honest_relays"] for row in rows),
        "mean_pdr_pct": mean(delivery), "pdr_sd_pp": stdev(delivery) if trials > 1 else None,
        "mean_gain_over_static_pp": mean(gains),
    }


def write_csv(destination: Path, rows):
    with destination.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def experiments(out: Path, seed: int, trials: int, rounds: int, per_source: int):
    out.mkdir(parents=True, exist_ok=True)
    groups = {(case.name, method.name): [] for case in SCENARIOS for method in METHODS}
    demo_evidence, demo_routes, demo_rounds, demo_suspects = [], [], [], []
    for trial in range(trials):
        packets = list(traffic(seed + trial, rounds, per_source))
        for case in SCENARIOS:
            baseline = None
            for method in METHODS:
                result, evidence, routes, by_round, ranked = simulate(case, method, packets, trial == 0)
                if method.name == "static":
                    baseline = result["pdr_pct"]
                tags = {"scenario": case.name, "method": method.name, "seed": seed + trial}
                groups[case.name, method.name].append({
                    **tags, **result, "gain_over_static_pp": result["pdr_pct"] - baseline
                })
                demo_evidence.extend({**tags, **row} for row in evidence)
                demo_routes.extend({**tags, **row} for row in routes)
                demo_rounds.extend({**tags, **row} for row in by_round)
                demo_suspects.extend({**tags, "rank": rank, **row}
                                     for rank, row in enumerate(ranked, 1))
    summary = [summarize(rows) for rows in groups.values()]
    write_csv(out / "summary.csv", summary)
    write_csv(out / "trials.csv", [row for rows in groups.values() for row in rows])
    write_csv(out / "relay_rounds.csv", demo_evidence)
    write_csv(out / "routes_by_round.csv", demo_routes)
    write_csv(out / "delivery_by_round.csv", demo_rounds)
    (out / "ranked_suspects.json").write_text(json.dumps(demo_suspects, indent=2), encoding="utf-8")
    settings = {
        "seed_start": seed, "trials_per_scenario": trials, "rounds": rounds,
        "packets_per_source_per_round": per_source, "round_minutes": ROUND_MINUTES,
        "min_windows": MIN_WINDOWS, "required_rounds": REQUIRED_ROUNDS,
        "methods": [asdict(method) for method in METHODS],
        "scenarios": [asdict(case) for case in SCENARIOS],
        "positions_m": NODES, "routes": ROUTES, "nominal_route_shares": ROUTE_SHARE,
    }
    (out / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")
    return settings, summary, demo_evidence, demo_routes, demo_rounds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2026, help="First random seed")
    parser.add_argument("--trials", type=int, default=40, help="Independent seeds per scenario")
    parser.add_argument("--rounds", type=int, default=12, help="Number of 30-minute rounds")
    parser.add_argument("--packets", type=int, default=200, help="Packets per source per round")
    parser.add_argument("--output", type=Path, default=Path("results"), help="Output folder")
    args = parser.parse_args()
    if min(args.trials, args.rounds, args.packets) < 1:
        parser.error("--trials, --rounds and --packets must be positive")
    from report import create_report

    data = experiments(args.output, args.seed, args.trials, args.rounds, args.packets)
    create_report(args.output, *data)
    print(f"Completed {args.trials} seeds x {len(SCENARIOS)} scenarios x {len(METHODS)} methods.")
    print(f"Report and CSVs: {args.output.resolve()}")


if __name__ == "__main__":
    main()
