"""python -m unittest discover -s ValueMapper/Benchmark"""
import unittest

from stats import interval, verdict


class VerdictTests(unittest.TestCase):
    def test_steady_small_difference_is_equivalent(self):
        self.assertEqual("equivalent", verdict([10.1, 10.2, 10.1], [10.0, 10.1, 10.0]))

    def test_steady_ten_percent_is_slower(self):
        self.assertEqual("slower", verdict([11.0, 11.1, 11.0], [10.0, 10.1, 10.0]))

    def test_steady_ten_percent_less_is_faster(self):
        self.assertEqual("faster", verdict([9.0, 9.1, 9.0], [10.0, 10.1, 10.0]))

    def test_noise_is_not_a_tie(self):
        # Overlapping ranges, which the old rule ranked as joint first
        self.assertEqual("inconclusive", verdict([9.0, 11.0, 13.0], [10.0, 10.0, 10.0]))

    def test_rounds_are_paired(self):
        # A machine twice as slow in one round does not widen the interval
        _, low, high = interval([10.0, 20.0, 10.0], [10.0, 20.0, 10.0])
        self.assertEqual((1.0, 1.0), (low, high))

    def test_too_few_rounds(self):
        with self.assertRaises(ValueError):
            verdict([1.0, 1.0], [1.0, 1.0])


if __name__ == "__main__":
    unittest.main()
