"""python -m unittest discover -s ValueMapper/Benchmark"""
import json
import tempfile
import unittest
from pathlib import Path

from compare import compare, futile, load
from run import invocations


def rounds(*means):
    return {number: {"Flat": mean} for number, mean in enumerate(means, 1)}


class CompareTests(unittest.TestCase):
    def test_pairs_by_round_number(self):
        candidate = {1: {"Flat": 10.0}, 2: {"Flat": 20.0}, 3: {"Flat": 10.0}, 4: {"Flat": 99.0}}
        base = {1: {"Flat": 10.0}, 2: {"Flat": 20.0}, 3: {"Flat": 10.0}}
        self.assertEqual((1.0, 1.0, 1.0, "equivalent"), compare(candidate, base)["Flat"])

    def test_two_rounds_give_no_result(self):
        self.assertEqual({}, compare(rounds(1, 1), rounds(1, 1)))

    def test_no_gain_is_futile(self):
        self.assertTrue(futile(compare(rounds(10, 10.1, 10), rounds(10, 10, 10.1)), 0.05))

    def test_real_gain_is_not_futile(self):
        self.assertFalse(futile(compare(rounds(9, 9.1, 9), rounds(10, 10.1, 10)), 0.05))

    def test_noise_is_not_futile(self):
        self.assertFalse(futile(compare(rounds(8, 10, 12), rounds(10, 10, 10)), 0.05))

    def test_nothing_measured_is_not_futile(self):
        self.assertFalse(futile({}, 0.05))


class LoadTests(unittest.TestCase):
    def test_reads_a_benchmark_without_a_memory_diagnoser(self):
        report = {"HostEnvironmentInfo": {}, "Benchmarks": [{
            "Type": "ColdUnseenBenchmarks", "Method": "ValueMapper",
            "Statistics": {"Mean": 5.0, "Median": 5.0, "StandardDeviation": 0, "StandardError": 0,
                           "ConfidenceInterval": {"Margin": 0}, "N": 15}}]}
        with tempfile.TemporaryDirectory() as out:
            run = Path(out) / "runtime-run1"
            (run / "results").mkdir(parents=True)
            (run / "results" / "x-report-full-compressed.json").write_text(json.dumps(report))
            (run / "done").touch()
            self.assertEqual({1: {("ColdUnseen", "ValueMapper"): 5.0}}, load(Path(out), "runtime"))


class InvocationTests(unittest.TestCase):
    def test_full_runs_everything_with_the_default_job(self):
        self.assertEqual([(["Flat", "ColdFlat"], [])], invocations(["Flat", "ColdFlat"], "full"))

    def test_short_profile_leaves_cold_jobs_alone(self):
        warm, cold = invocations(["Flat", "ColdFlat"], "quick")
        self.assertEqual(["Flat"], warm[0])
        self.assertIn("--iterationCount", warm[1])
        self.assertEqual((["ColdFlat"], []), cold)


if __name__ == "__main__":
    unittest.main()
