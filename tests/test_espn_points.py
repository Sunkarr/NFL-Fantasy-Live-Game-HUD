import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from src.espn_client import ESPNFantasyClient, espn_player_week_points


def player(pid, name, week_points=None, week=16, pos_id=1):
    stats = [
        # Season total and projection must be ignored
        {"seasonId": 2026, "scoringPeriodId": 0, "statSourceId": 0, "appliedTotal": 250.0},
        {"seasonId": 2026, "scoringPeriodId": week, "statSourceId": 1, "appliedTotal": 18.0},
    ]
    if week_points is not None:
        stats.append({"seasonId": 2026, "scoringPeriodId": week, "statSourceId": 0, "appliedTotal": week_points})
    return {"id": pid, "fullName": name, "defaultPositionId": pos_id, "stats": stats}


def entry(p, slot):
    return {"lineupSlotId": slot, "playerPoolEntry": {"player": p}}


def league(schedule, matchup_periods=None):
    return {
        "scoringPeriodId": 16,
        "settings": {
            "name": "ESPN Test League",
            "scheduleSettings": {"matchupPeriods": matchup_periods or {str(w): [w] for w in range(1, 18)}},
            "scoringSettings": {"scoringItems": [
                {"statId": 4, "points": 6.0},
                {"statId": 80, "points": 3.0},
                {"statId": 99, "points": 1.0},
            ]},
        },
        "members": [{"id": "m1", "displayName": "One"}, {"id": "m2", "displayName": "Two"}],
        "teams": [
            {"id": 1, "name": "Alpha", "primaryOwner": "m1", "roster": {"entries": [
                entry(player(990101, "Alpha Quarterback", 21.36), 0),
                entry(player(990102, "Alpha Runner", 7.5), 2),
                entry(player(990103, "Alpha Bench", 12.0), 20),
            ]}},
            {"id": 2, "name": "Beta", "primaryOwner": "m2", "roster": {"entries": [
                entry(player(990201, "Beta Receiver", 3.0), 4),
                entry(player(990202, "Beta Kicker"), 17),  # hasn't played yet
            ]}},
        ],
        "schedule": schedule,
    }


def run(coro):
    return asyncio.run(coro)


class TestESPNPoints(unittest.TestCase):
    def setUp(self):
        self.espn = ESPNFantasyClient(league_id="123", season="2026")

    def bundle(self, raw, week=16):
        with patch.object(ESPNFantasyClient, "get_raw_league_data", AsyncMock(return_value=raw)) as mock_raw:
            result = run(self.espn.get_league_bundle(week, season="2026"))
            mock_raw.assert_awaited_once_with(week)
        return result

    def test_week_points_use_actual_stats_of_that_week(self):
        self.assertEqual(espn_player_week_points(player(1, "A", 9.876), 16), 9.88)
        self.assertIsNone(espn_player_week_points(player(1, "A"), 16))
        self.assertIsNone(espn_player_week_points(player(1, "A", 5.0, week=15), 16))

    def test_teams_and_players_get_espn_points(self):
        raw = league([
            {"id": 7, "matchupPeriodId": 16, "home": {"teamId": 1, "totalPoints": 0}, "away": {"teamId": 2, "totalPoints": 0}},
            {"id": 8, "matchupPeriodId": 15, "home": {"teamId": 1}, "away": {"teamId": 2}},
        ])
        info, _, _, matchups = self.bundle(raw)

        self.assertEqual(len(matchups), 2)
        by_team = {m["roster_id"]: m for m in matchups}
        alpha, beta = by_team[1], by_team[2]
        self.assertEqual(alpha["matchup_id"], 7)
        # Only starters count for the team; the bench player has points but doesn't add up
        self.assertAlmostEqual(alpha["points"], 28.86)
        self.assertEqual(len(alpha["players_points"]), 3)
        self.assertIn(12.0, alpha["players_points"].values())
        self.assertAlmostEqual(beta["points"], 3.0)
        self.assertEqual(len(beta["players_points"]), 1)

        # Scoring rules are translated to the keys used for highlight detection
        rules = info["scoring_settings"]
        self.assertEqual(rules["pass_td"], 6.0)
        self.assertEqual(rules["fgm_30_39"], 3.0)
        self.assertEqual(rules["sack"], 1.0)

    def test_matchup_lineup_wins_over_team_roster(self):
        live_alpha = {"entries": [entry(player(990103, "Alpha Bench", 12.0), 0), entry(player(990101, "Alpha Quarterback", 21.36), 20)]}
        raw = league([
            {"id": 7, "matchupPeriodId": 16,
             "home": {"teamId": 1, "rosterForCurrentScoringPeriod": live_alpha},
             "away": {"teamId": 2}},
        ])
        _, _, _, matchups = self.bundle(raw)
        alpha = next(m for m in matchups if m["roster_id"] == 1)
        self.assertEqual(len(alpha["starters"]), 1)
        self.assertAlmostEqual(alpha["points"], 12.0)

    def test_two_week_playoff_round_adds_earlier_week(self):
        raw = league(
            [{"id": 9, "matchupPeriodId": 15,
              "home": {"teamId": 1, "pointsByScoringPeriod": {"15": 100.0, "16": 28.86}},
              "away": {"teamId": 2, "pointsByScoringPeriod": {"15": 90.5}}}],
            matchup_periods={**{str(w): [w] for w in range(1, 15)}, "15": [15, 16], "16": [17]},
        )
        _, _, _, matchups = self.bundle(raw)
        by_team = {m["roster_id"]: m for m in matchups}
        self.assertEqual(by_team[1]["matchup_id"], 9)
        self.assertAlmostEqual(by_team[1]["points"], 128.86)
        self.assertAlmostEqual(by_team[2]["points"], 93.5)

    def test_falls_back_to_espn_team_total_without_player_stats(self):
        raw = league([{"id": 7, "matchupPeriodId": 16,
                       "home": {"teamId": 1, "totalPointsLive": 55.5},
                       "away": {"teamId": 2, "totalPoints": 40.0}}])
        for t in raw["teams"]:
            for e in t["roster"]["entries"]:
                e["playerPoolEntry"]["player"]["stats"] = []
        _, _, _, matchups = self.bundle(raw)
        by_team = {m["roster_id"]: m for m in matchups}
        self.assertEqual(by_team[1]["points"], 55.5)
        self.assertEqual(by_team[2]["points"], 40.0)

    def test_request_asks_for_week_stats_and_live_scores(self):
        resp = MagicMock(status_code=200)
        resp.json.return_value = {"ok": True}
        with patch.object(self.espn.client, "get", AsyncMock(return_value=resp)) as mock_get:
            self.assertEqual(run(self.espn.get_raw_league_data(16)), {"ok": True})
        params = mock_get.call_args.kwargs["params"]
        self.assertIn(("scoringPeriodId", 16), params)
        self.assertIn(("view", "mMatchupScore"), params)
        self.assertIn(("view", "mRoster"), params)


if __name__ == "__main__":
    unittest.main()
