"""Regression tests for hop-by-hop monitoring."""

import unittest

from simulator import (
    BUSY, LAYERS, LINK_SUCCESS, METHODS, POSITIONS, PRIMARY, Observation, Scenario,
    Sink, avoid_suspects, simulate, traffic,
)

PROPOSED = METHODS[3]


def controlled_packets(omit_half=False):
    batch = []
    for slot in range(200):
        omission = 0.1 if omit_half and slot % 2 == 0 else 0.9
        packet = (0.0, omission, 0.9, 0.0) * len(LAYERS) + (0.0,)
        batch.append(packet)
    return [batch] * 3


class MultiHopTests(unittest.TestCase):
    def test_ten_nodes_and_monitor_at_each_layer(self):
        self.assertEqual(len(POSITIONS), 10)
        result, reports, _, _, _ = simulate(Scenario("honest", BUSY), PROPOSED, controlled_packets(), True)
        pairs = {(row["monitor"], row["relay"]) for row in reports}
        self.assertTrue({("Source", "R1"), ("R1", "R3"), ("R3", "R5"), ("R5", "R7")} <= pairs)
        self.assertTrue(all("Sink" not in pair for pair in pairs))
        self.assertEqual(result["delivered"], result["sent"])

    def test_separate_link_expectations_for_two_monitors(self):
        sink = Sink(PROPOSED)
        first = Observation(accepted=60, tx_busy=30, observable=30, heard=21)
        second = Observation(accepted=35, overlap=15, observable=20, heard=13)
        result = sink.evaluate("R3", [("R1", first), ("R2", second)], 30)
        expected = 30 * LINK_SUCCESS["R1", "R3"] + 20 * LINK_SUCCESS["R2", "R3"]
        self.assertEqual(result["used_windows"], 50)
        self.assertAlmostEqual(result["expected_heard"], expected)
        self.assertAlmostEqual(result["trust"], 34 / expected)

    def test_honest_silence_does_not_flag_a_relay(self):
        case = Scenario("missing report", BUSY, silent_reporter="R3")
        result, reports, evidence, _, _ = simulate(case, PROPOSED, controlled_packets(), True)
        self.assertTrue(any(row["monitor"] == "R3" and not row["report_arrived"] for row in reports))
        self.assertTrue(all("R3" not in row["reporting_monitors"] for row in evidence if row["relay"] == "R5"))
        self.assertEqual(result["false_alerts"], 0)

    def test_upstream_can_confirm_silent_grayhole_and_reroute_next_round(self):
        case = Scenario("drops and missing report", BUSY, 0.5, "R3")
        result, reports, evidence, routes, ranking = simulate(case, PROPOSED, controlled_packets(True), True)
        self.assertEqual(result["detection_min"], 60)
        self.assertEqual(ranking[0]["relay"], "R3")
        decision = next(row for row in evidence if row["relay"] == "R3" and row["confirmed_this_round"])
        self.assertIn("R1", decision["reporting_monitors"])
        self.assertTrue(any(row["monitor"] == "R3" and not row["report_arrived"] for row in reports))
        first, second, third = [row["hop_attempts"] for row in routes if row["relay"] == "R3"]
        self.assertGreater(first, 0)
        self.assertGreater(second, 0)
        self.assertEqual(third, 0)

    def test_missing_evidence_breaks_confirmation_streak(self):
        sink = Sink(PROPOSED)
        weak = [("R1", Observation(accepted=25, observable=25, heard=0))]
        self.assertEqual(sink.evaluate("R3", weak, 30)["flag_streak"], 1)
        unscored = sink.evaluate("R3", [], 60)
        self.assertIsNone(unscored["trust"])
        self.assertEqual(unscored["flag_streak"], 0)
        self.assertFalse(sink.evaluate("R3", weak, 90)["confirmed_this_round"])
        self.assertTrue(sink.evaluate("R3", weak, 120)["confirmed_this_round"])

    def test_fallback_packet_accounting_and_reproducibility(self):
        self.assertEqual(avoid_suspects(PRIMARY, {"R3"}), ("R1", "R4", "R5", "R7"))
        self.assertEqual(avoid_suspects(PRIMARY, {"R3", "R4"}), PRIMARY)
        case = Scenario("drops", BUSY, 0.5)
        for method in METHODS:
            result, reports, _, _, _ = simulate(case, method, traffic(21, 3, 240), True)
            self.assertEqual(result["sent"], result["acoustic_loss"] +
                             result["relay_omission"] + result["delivered"])
            for row in reports:
                self.assertEqual(row["accepted"], sum(row[key] for key in
                                 ("observable", "tx_busy", "overlap", "receiver_fault")))
                self.assertLessEqual(row["heard"], row["observable"])
            self.assertEqual(result, simulate(case, method, traffic(21, 3, 240))[0])


if __name__ == "__main__":
    unittest.main()
