import unittest

from src.state_engine import HUDStateEngine


classify = HUDStateEngine._classify_highlight


class TestHighlightClassification(unittest.TestCase):
    def test_td_in_stats_is_touchdown(self):
        old = {"rec_yd": 20, "rec_td": 0}
        cur = {"rec_yd": 32, "rec_td": 1}
        self.assertEqual(classify("WR", 7.2, cur, old), ("touchdown", True))

    def test_fresh_stats_without_td_are_big_play(self):
        old = {"rush_yd": 10}
        cur = {"rush_yd": 70}
        self.assertEqual(classify("RB", 6.0, cur, old), ("big_play", False))

    def test_stale_stats_and_td_sized_jump_is_touchdown(self):
        # Points already moved, stats not yet: a jump worth a TD counts as one
        stats = {"rec_yd": 40, "rec_td": 0}
        self.assertEqual(classify("WR", 7.1, stats, dict(stats)), ("touchdown", True))
        self.assertEqual(classify("TE", 6.0, {}, {}), ("touchdown", True))

    def test_stale_stats_and_small_jump_is_big_play(self):
        stats = {"rec_yd": 40}
        self.assertEqual(classify("WR", 5.4, stats, dict(stats)), ("big_play", False))

    def test_stale_qb_uses_pass_td_value(self):
        stats = {"pass_yd": 150}
        self.assertEqual(classify("QB", 5.2, stats, dict(stats)), ("touchdown", True))
        self.assertEqual(
            classify("QB", 5.2, stats, dict(stats), {"pass_td": 6.0, "rush_td": 6.0}),
            ("big_play", False),
        )

    def test_league_td_value_is_used(self):
        self.assertEqual(classify("RB", 5.5, {}, {}, {"rush_td": 4.0, "rec_td": 4.0}), ("touchdown", True))

    def test_kicker_and_defense(self):
        self.assertEqual(classify("K", 5.0, {"fgm": 2}, {"fgm": 1}), ("field_goal", False))
        self.assertEqual(classify("DEF", 6.0, {"def_td": 1}, {"def_td": 0}), ("touchdown", True))
        self.assertEqual(classify("DEF", 6.0, {}, {}), ("def_stop", False))


if __name__ == "__main__":
    unittest.main()
