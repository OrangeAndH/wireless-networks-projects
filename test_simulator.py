"""Regression tests for the published examples and the packet-to-route decision path."""

import unittest

from simulator import (
    BUSY, METHODS, ROUTES, SCENARIOS, Evidence, PacketDraws, Scenario, SinkDetector,
    choose_routes, estimated_drop, link_reception, monitor_state, simulate, traffic,
)

STATIC, FIXED, CHANNEL, PROPOSED, SENSITIVE = METHODS


class DetectorTests(unittest.TestCase):
    def test_project_trust_example(self):
        evidence = Evidence(accepted=100, tx_busy=20, observable=80, heard=60)
        self.assertEqual(evidence.evaluate(FIXED, 0.90), (100, 100, 0.60))
        _, expected, trust = evidence.evaluate(PROPOSED, 0.90)
        self.assertAlmostEqual(expected, 72)
        self.assertAlmostEqual(trust, 5 / 6)
        self.assertAlmostEqual(estimated_drop(trust), 100 / 6)
        self.assertEqual(estimated_drop(1.05), 0)

    def test_all_block_reasons_and_minimum_samples(self):
        report = Evidence()
        for draw, expected in ((0.05, "tx_busy"), (0.30, "overlap"),
                               (0.45, "receiver_fault"), (0.80, "observable")):
            state = monitor_state(draw, BUSY)
            self.assertEqual(state, expected)
            for _ in range(10):
                report.record(state, state == "observable")
        self.assertEqual((report.accepted, report.observable, report.heard), (40, 10, 10))
        self.assertEqual(report.evaluate(PROPOSED, 0.90), (10, 9, None))
        self.assertEqual(report.evaluate(CHANNEL, 0.90), (40, 36, 10 / 36))

    def test_consecutive_confirmation_and_ranking(self):
        sink = SinkDetector(PROPOSED)
        self.assertEqual(sink.update("R1", 0.40, 30), (True, False))
        self.assertEqual(sink.update("R1", 0.75, 60), (False, False))
        self.assertEqual(sink.update("R1", 0.45, 90), (True, False))
        self.assertEqual(sink.update("R1", None, 120), (False, False))
        self.assertEqual(sink.update("R1", 0.60, 150), (False, False))
        self.assertEqual(sink.update("R1", 0.40, 180), (True, False))
        self.assertEqual(sink.update("R1", 0.45, 210), (True, True))
        self.assertEqual(sink.update("R1", 0.20, 240), (True, False))
        sink.update("R2", 0.20, 180)
        sink.update("R2", 0.15, 210)
        ranked = sink.ranked_suspects()
        self.assertEqual([row["relay"] for row in ranked], ["R2", "R1"])
        self.assertEqual(ranked[1]["confirmed_minute"], 210)

    def test_rerouting_only_after_confirmation(self):
        batches = [{source: [PacketDraws(0, 0.1, 0.9, 0, 0)] * 100 for source in ROUTES}] * 3
        case = Scenario("test", BUSY, 1)
        result, evidence, routes, _, ranked = simulate(case, PROPOSED, batches, True)
        self.assertEqual(result["detection_min"], 60)
        self.assertEqual([row["relay"] for row in ranked], ["R1"])
        r1_routes = [row["routed"] for row in routes if row["relay"] == "R1"]
        r3_routes = [row["routed"] for row in routes if row["relay"] == "R3"]
        self.assertEqual(r1_routes, [75, 75, 0])
        self.assertEqual(r3_routes, [10, 10, 85])
        r1_trust = [row["trust"] for row in evidence if row["relay"] == "R1"]
        self.assertEqual(r1_trust, [0, 0, None])

    def test_use_planned_routes_if_all_relays_are_suspect(self):
        routes = ROUTES["S1"]
        self.assertEqual(choose_routes(routes, set(routes), {}), routes)

    def test_upstream_loss_produces_no_observation(self):
        batches = [{source: [PacketDraws(0.999, 0, 0.999, 0, 0)] * 50 for source in ROUTES}]
        result, evidence, _, _, _ = simulate(SCENARIOS[-1], PROPOSED, batches, True)
        self.assertEqual(result["upstream_loss"], 100)
        self.assertEqual(sum(row["accepted"] for row in evidence), 0)
        self.assertTrue(all(row["trust"] is None for row in evidence))

    def test_packet_accounting_and_seed_reproducibility(self):
        self.assertGreater(link_reception("S1", "R1"), link_reception("S1", "Sink"))
        for method in METHODS:
            batches = list(traffic(2026, 3, 100))
            result, evidence, routes, rounds, _ = simulate(SCENARIOS[3], method, batches, True)
            self.assertEqual(result["sent"], 600)
            self.assertEqual(sum(row["routed"] for row in routes), 600)
            self.assertEqual(result["sent"], sum(result[key] for key in (
                "delivered", "upstream_loss", "relay_omission", "downstream_loss"
            )))
            self.assertEqual(result["delivered"], sum(row["delivered"] for row in rounds))
            for row in evidence:
                self.assertEqual(row["accepted"], sum(row[key] for key in (
                    "tx_busy", "overlap", "receiver_fault", "observable"
                )))
                self.assertLessEqual(row["heard"], row["observable"])
            repeated = simulate(SCENARIOS[3], method, traffic(2026, 3, 100), True)
            self.assertEqual(result, repeated[0])


if __name__ == "__main__":
    unittest.main()
