import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from src.espn_client import ESPN_PROJECTED, ESPNFantasyClient, espn_player_week_points
from src.nfl_game_tracker import NFLGameTracker, TeamGameInfo
from src.sleeper_client import SleeperClient
from src.state_engine import HUDStateEngine, calculate_fantasy_points, live_projection, projected_stats_for_rules
from src.ws_manager import ConnectionManager


def run(coro):
    return asyncio.run(coro)


def game(team, state, progress):
    return TeamGameInfo(team=team, state=state, raw_state=state, clock="", progress_pct=progress,
                        detail="", minutes_elapsed=progress * 60)


class TestProjectionMath(unittest.TestCase):
    def test_projection_moves_from_pregame_to_actual_points(self):
        self.assertAlmostEqual(live_projection(0.0, 16.0, 0.0), 16.0)
        self.assertAlmostEqual(live_projection(10.0, 16.0, 0.5), 18.0)
        self.assertAlmostEqual(live_projection(21.0, 16.0, 1.0), 21.0)

    def test_defense_does_not_add_its_shutout_points(self):
        self.assertAlmostEqual(live_projection(10.0, 7.0, 0.0, "DEF"), 7.0)
        self.assertAlmostEqual(live_projection(4.0, 7.0, 1.0, "DEF"), 4.0)

    def test_player_who_is_out_keeps_only_their_points(self):
        self.assertAlmostEqual(live_projection(3.0, 16.0, 0.25, "RB", is_out=True), 3.0)

    def test_kicking_stats_without_own_projection(self):
        stats = {"fga": 3.0, "fgm": 2.5, "fgm_50p": 0.5}
        rules = {"fgm_50_59": 5.0, "fgm_60p": 6.0, "fgmiss": -1.0}
        self.assertAlmostEqual(calculate_fantasy_points(projected_stats_for_rules(stats, rules), rules), 2.0)
        rules = {"fgm_50p": 5.0, "fgm_50_59": 5.0}
        self.assertAlmostEqual(calculate_fantasy_points(projected_stats_for_rules(stats, rules), rules), 2.5)


class TestProjectionSources(unittest.TestCase):
    def test_sleeper_projections_are_cached_and_errors_are_not_retried_every_poll(self):
        client = SleeperClient(league_id="1")
        resp = MagicMock(status_code=200)
        resp.json.return_value = {"10": {"rec": 5.0}}
        client.client.get = AsyncMock(return_value=resp)
        for _ in range(2):
            self.assertEqual(run(client.get_weekly_projections("2026", 16)), {"10": {"rec": 5.0}})
        self.assertEqual(client.client.get.await_count, 1)

        client.client.get = AsyncMock(side_effect=RuntimeError("down"))
        for _ in range(2):
            self.assertEqual(run(client.get_weekly_projections("2026", 17)), {})
        self.assertEqual(client.client.get.await_count, 1)

    def test_espn_projection_survives_a_matchup_lineup_without_it(self):
        def player(*stats):
            return {"id": 990101, "fullName": "Alpha Quarterback", "stats": [
                {"scoringPeriodId": 16, "statSourceId": source, "appliedTotal": pts} for source, pts in stats]}

        self.assertEqual(espn_player_week_points(player((0, 9.0), (1, 18.0)), 16, ESPN_PROJECTED), 18.0)
        espn = ESPNFantasyClient(league_id="1", season="2026")
        pid = espn.map_espn_player_to_sleeper(player())
        live = {"entries": [{"lineupSlotId": 0, "playerPoolEntry": {"player": player((0, 9.0))}}]}
        matchup = espn._build_matchup_entry(
            1, 1, {"rosterForCurrentScoringPeriod": live}, 16, [pid], [pid], {}, {pid: 18.0})
        self.assertEqual(matchup["players_points"], {pid: 9.0})
        self.assertEqual(matchup["players_projected"], {pid: 18.0})

    def test_overtime_counts_as_full_playing_time(self):
        tracker = NFLGameTracker()
        resp = MagicMock()
        resp.json.return_value = {"events": [{"competitions": [{
            "status": {"type": {"state": "in"}, "period": 5, "displayClock": "10:00"},
            "competitors": [{"id": "1", "team": {"id": "1", "abbreviation": "KC"}}],
        }]}]}
        tracker.client.get = AsyncMock(return_value=resp)
        self.assertEqual(run(tracker.fetch_scoreboard())["KC"].minutes_elapsed, 60.0)


class TestTeamProjection(unittest.TestCase):
    def refresh(self, projections, week_override=None, games=True):
        engine = HUDStateEngine(ConnectionManager())
        engine.platform = "sleeper"
        engine.week_override = week_override
        s = engine.sleeper
        s.players_dict = {
            "1": {"full_name": "A One", "position": "WR", "team": "KC"},
            "2": {"full_name": "B Two", "position": "WR", "team": "BUF"},
        }
        s.get_nfl_state = AsyncMock(return_value={"week": 16, "season": "2026", "season_type": "regular"})
        s.get_league_info = AsyncMock(return_value={"scoring_settings": {"rec": 1.0}})
        s.get_league_users = AsyncMock(return_value=[])
        s.get_league_rosters = AsyncMock(return_value=[])
        s.get_matchups = AsyncMock(return_value=[
            {"roster_id": 1, "matchup_id": 1, "points": 12.0, "starters": ["1"], "players_points": {"1": 12.0}},
            {"roster_id": 2, "matchup_id": 1, "points": 0.0, "starters": ["2"], "players_points": {"2": 0.0}},
        ])
        s.get_weekly_stats = AsyncMock(return_value={})
        s.get_weekly_projections = AsyncMock(return_value=projections)
        engine.nfl_tracker.team_status_cache = (
            {"KC": game("KC", "post", 1.0), "BUF": game("BUF", "pre", 0.0)} if games else {})
        engine.nfl_tracker.fetch_scoreboard = AsyncMock()
        engine.nfl_tracker.fetch_injuries = AsyncMock(return_value={})
        m = run(engine.refresh_state(is_initial=True)).matchups[0]
        return m.team_a.projected_points, m.team_b.projected_points

    def test_team_behind_can_be_projected_to_win(self):
        self.assertEqual(self.refresh({"1": {"rec": 10.0}, "2": {"rec": 15.0}}), (12.0, 15.0))

    def test_no_projection_without_data_games_or_for_other_weeks(self):
        projections = {"1": {"rec": 10.0}, "2": {"rec": 15.0}}
        self.assertEqual(self.refresh({}), (0.0, 0.0))
        self.assertEqual(self.refresh(projections, games=False), (0.0, 0.0))
        self.assertEqual(self.refresh(projections, week_override=15), (0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
