import unittest

from adaptive import decided, undecided


def rounds(*means):
    return dict(enumerate(means, 1))


class AdaptiveTests(unittest.TestCase):
    def test_two_rounds_are_never_enough(self):
        self.assertFalse(decided(rounds(100, 100), rounds(200, 200)))

    def test_clear_difference_stops_at_three(self):
        self.assertTrue(decided(rounds(100, 101, 99), rounds(200, 201, 199)))

    def test_equivalence_needs_five(self):
        self.assertFalse(decided(rounds(100, 100, 100), rounds(100, 100, 100)))
        self.assertTrue(decided(rounds(*[100] * 5), rounds(*[100] * 5)))

    def test_difference_near_the_margin_continues(self):
        self.assertFalse(decided(rounds(105, 105, 105), rounds(100, 100, 100)))

    def test_only_unclear_classes_are_repeated(self):
        data = {
            ("libraries", "Flat", "ValueMapper"): rounds(100, 100, 100),
            ("libraries", "Flat", "Mapperly"): rounds(100, 100, 100),
            ("libraries", "Graph10", "ValueMapper"): rounds(900, 900, 900),
            ("libraries", "Graph10", "Mapperly"): rounds(100, 100, 100),
        }
        self.assertEqual(["Flat"], undecided(data))


if __name__ == "__main__":
    unittest.main()
