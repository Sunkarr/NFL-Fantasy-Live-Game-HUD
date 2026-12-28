import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock

from src.espn_client import ESPNFantasyClient
from src.nfl_game_tracker import NFLGameTracker
from src.standings import (
    SETTLE_SECONDS, SlotWatcher, group_slots, is_regular_season, live_table, official_table, playoff_cutoff,
    simulated_tables, standings_message
)
from src.state_engine import HUDStateEngine
from src.ws_manager import ConnectionManager

HOUR = 3600


def run(coro):
    return asyncio.run(coro)


def game(kickoff, done=False):
    return {"kickoff": kickoff, "done": done}


def roster(rid, wins, losses, points):
    return {"roster_id": rid, "settings": {
        "wins": wins, "losses": losses, "ties": 0, "fpts": int(points), "fpts_decimal": round(points % 1 * 100)}}


def entry(rid, matchup, points):
    return {"roster_id": rid, "matchup_id": matchup, "points": points}


LEAGUE = {"settings": {"playoff_week_start": 15, "playoff_teams": 2, "start_week": 1}}
ROSTERS = [roster(1, 2, 0, 250.5), roster(2, 1, 1, 260), roster(3, 1, 1, 240), roster(4, 0, 2, 200)]


class TestSlots(unittest.TestCase):
    def test_groups_by_kickoff(self):
        slots = group_slots([game(3 * HOUR + 1200), game(0), game(3 * HOUR), game(0)])
        self.assertEqual([len(s) for s in slots], [2, 2])

    def test_reports_each_slot_once_when_all_its_games_are_over(self):
        watcher = SlotWatcher()
        late = game(4 * HOUR)
        self.assertFalse(watcher.check("w", [game(0), game(0), late], 0))
        self.assertFalse(watcher.check("w", [game(0, True), game(0), late], 10))
        self.assertFalse(watcher.check("w", [game(0, True), game(0, True), late], 20))
        self.assertFalse(watcher.check("w", [game(0, True), game(0, True), late], 19 + SETTLE_SECONDS))
        self.assertTrue(watcher.check("w", [game(0, True), game(0, True), late], 20 + SETTLE_SECONDS))
        self.assertFalse(watcher.check("w", [game(0, True), game(0, True), late], 30 + SETTLE_SECONDS))

    def test_ignores_slots_that_were_over_before(self):
        watcher = SlotWatcher()
        for now in (0, 1000):
            self.assertFalse(watcher.check("a", [game(0, True)], now))
        self.assertFalse(watcher.check("b", [game(0, True)], 2000))

    def test_tracker_skips_postponed_games(self):
        def event(name, state):
            return {"date": "2026-12-27T18:00Z", "competitions": [
                {"status": {"type": {"name": name, "state": state}}, "competitors": []}]}
        tracker = NFLGameTracker()
        resp = MagicMock()
        resp.json.return_value = {"week": {"number": 16}, "events": [
            event("STATUS_FINAL", "post"), event("STATUS_POSTPONED", "pre")]}
        tracker.client.get = AsyncMock(return_value=resp)
        run(tracker.fetch_scoreboard())
        self.assertEqual((tracker.games, tracker.games_week), ([game(1798394400.0, True)], 16))


class TestTable(unittest.TestCase):
    def test_playoff_start_depends_on_the_league(self):
        self.assertTrue(is_regular_season(LEAGUE, 14))
        self.assertFalse(is_regular_season(LEAGUE, 15))
        self.assertTrue(is_regular_season({"settings": {"playoff_week_start": 16}}, 15))
        self.assertFalse(is_regular_season({"name": "No settings"}, 3))

    def test_playoff_line_only_where_it_is_right(self):
        self.assertEqual(playoff_cutoff({"settings": {"playoff_teams": 6}}, 12), 6)
        self.assertEqual(playoff_cutoff({"settings": {"playoff_teams": 6}}, 6), 0)  # Everyone gets in
        self.assertEqual(playoff_cutoff({"settings": {"playoff_teams": 6, "divisions": 2}}, 12), 0)
        self.assertEqual(playoff_cutoff({}, 12), 0)

    def test_leaders_get_the_win(self):
        official = official_table(ROSTERS)
        self.assertEqual([official[r]["rank"] for r in (1, 2, 3, 4)], [1, 2, 3, 4])
        live = live_table(official, [entry(1, 1, 50), entry(3, 1, 80.5), entry(2, 2, 0), entry(4, 2, 0)], LEAGUE, 3)
        self.assertEqual((live[3]["wins"], live[3]["points"], live[3]["rank"]), (2, 320.5, 1))
        self.assertEqual((live[1]["losses"], live[1]["rank"]), (1, 2))
        self.assertEqual((live[2]["wins"], live[2]["losses"], live[2]["ties"]), (1, 1, 0))  # Not started
        self.assertEqual(official[3]["wins"], 1)

    def test_does_not_count_a_scored_week_twice(self):
        official = official_table(ROSTERS)
        self.assertEqual(live_table(official, [entry(1, 1, 50), entry(3, 1, 80)], LEAGUE, 2), official)

    def test_median_leagues_get_a_second_result(self):
        league = {"settings": {**LEAGUE["settings"], "league_average_match": 1}}
        live = live_table(official_table([roster(i, 0, 0, 0) for i in (1, 2, 3, 4)]),
                          [entry(1, 1, 100), entry(2, 1, 90), entry(3, 2, 80), entry(4, 2, 70)], league, 1)
        self.assertEqual([(live[i]["wins"], live[i]["losses"]) for i in (1, 2, 3, 4)], [(2, 0), (1, 1), (1, 1), (0, 2)])

    def test_simulation_has_a_full_season(self):
        before, after = simulated_tables(list(range(1, 13)), 12)
        self.assertTrue(all(r["wins"] + r["losses"] + r["ties"] == 12 for r in after.values()))
        self.assertTrue(all(r["wins"] + r["losses"] + r["ties"] == 11 for r in before.values()))
        self.assertEqual(sorted(r["rank"] for r in after.values()), list(range(1, 13)))
        self.assertNotEqual([before[r]["rank"] for r in before], [after[r]["rank"] for r in before])
        self.assertEqual(len(standings_message(before, after, {}, 12, 6)["rows"]), 12)


class TestEspn(unittest.TestCase):
    def test_records_and_playoffs(self):
        def match(period, home, away, winner="UNDECIDED"):
            return {"matchupPeriodId": period, "winner": winner,
                    "home": {"teamId": 1, "totalPoints": home}, "away": {"teamId": 2, "totalPoints": away}}
        records = ESPNFantasyClient._records_before([match(1, 90, 80, "HOME"), match(2, 70, 75), match(3, 10, 5)], 3)
        self.assertEqual(records[1], {"wins": 1, "losses": 1, "ties": 0, "fpts": 160.0})
        self.assertEqual(records[2], {"wins": 1, "losses": 1, "ties": 0, "fpts": 155.0})
        settings = {"scheduleSettings": {
            "matchupPeriodCount": 13, "playoffTeamCount": 4,
            "matchupPeriods": {**{str(p): [p] for p in range(1, 13)}, "13": [13, 14], "14": [15, 16]}}}
        self.assertEqual(ESPNFantasyClient._season_settings(settings), {"playoff_week_start": 15, "playoff_teams": 4, "divisions": 0})
        self.assertEqual(ESPNFantasyClient._season_settings({})["playoff_week_start"], 0)


class TestEngine(unittest.TestCase):
    def shown(self, week=3, enabled=True):
        """What is broadcast when a slot ends."""
        engine = HUDStateEngine(ConnectionManager())
        engine.platform = "sleeper"
        engine.display_settings.standings_enabled = enabled
        s = engine.sleeper
        s.players_dict = {}
        s.get_nfl_state = AsyncMock(return_value={"week": week, "season": "2026", "season_type": "regular"})
        s.get_league_info = AsyncMock(return_value=LEAGUE)
        s.get_league_users = AsyncMock(return_value=[])
        s.get_league_rosters = AsyncMock(return_value=ROSTERS)
        s.get_matchups = AsyncMock(return_value=[entry(1, 1, 50), entry(3, 1, 80.5), entry(2, 2, 9), entry(4, 2, 5)])
        s.get_weekly_stats = AsyncMock(return_value={})
        s.get_weekly_projections = AsyncMock(return_value={})
        engine.nfl_tracker.fetch_scoreboard = AsyncMock()
        engine.nfl_tracker.fetch_injuries = AsyncMock(return_value={})
        engine.nfl_tracker.games_week = week
        engine.ws_manager.broadcast = AsyncMock()
        engine.nfl_tracker.games = [game(0)]
        run(engine.refresh_state(is_initial=True))
        engine.nfl_tracker.games = [game(0, True)]
        run(engine.refresh_state())
        for key in engine.slot_watcher.finished_at:
            engine.slot_watcher.finished_at[key] -= SETTLE_SECONDS
        run(engine.refresh_state())
        run(engine.refresh_state())
        messages = [c.args[0] for c in engine.ws_manager.broadcast.call_args_list]
        return [m["standings"] for m in messages if m["type"] == "SHOW_STANDINGS"]

    def test_shows_the_table_once_after_a_slot(self):
        shown = self.shown()
        self.assertEqual(len(shown), 1)
        self.assertEqual([r["roster_id"] for r in shown[0]["rows"]], [3, 1, 2, 4])
        self.assertEqual((shown[0]["playoff_cutoff"], shown[0]["duration_seconds"]), (2, 60))

    def test_not_in_the_playoffs_or_when_turned_off(self):
        self.assertEqual(self.shown(week=15), [])
        self.assertEqual(self.shown(enabled=False), [])


if __name__ == "__main__":
    unittest.main()
