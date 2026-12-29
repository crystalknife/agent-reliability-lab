"""The ladder of finrel-core-1 (scripts/core_ladder.py): its exact test is the one of `finbench compare`."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import core_ladder as L  # noqa: E402
from minilab.finbench.compare import sign_flip_p  # noqa: E402


class Ladder(unittest.TestCase):
    def test_the_p_value_is_that_of_the_paired_comparison(self):
        rnd = random.Random(4)
        for n in (3, 12, 16):                                               # there `compare` counts every sign, as this script always does
            units = [rnd.randint(-4, 4) for _ in range(n)]
            self.assertAlmostEqual(L.p_value(units), sign_flip_p([u / 4 for u in units]))
        units = [rnd.choice((0, 0, 1, 2, -1)) for _ in range(67)]           # there it draws 20,000 of them
        self.assertAlmostEqual(L.p_value(units), sign_flip_p([u / 4 for u in units]), delta=0.02)
        self.assertEqual(L.p_value([0] * 67), 1)

    def test_a_larger_difference_is_found_more_often_and_none_hardly_ever(self):
        for fails in L.WAYS.values():
            none, some, much = (L.power(fails, 0.1, 0.1 + d, 300) for d in (0, 0.1, 0.3))
            self.assertLess(none, 0.1)
            self.assertLess(some, much)
            self.assertGreater(much, 0.8)


if __name__ == "__main__":
    unittest.main()
