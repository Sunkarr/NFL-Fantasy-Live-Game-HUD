"""Live standings: the table as it would look if the fantasy week ended now, and when to show it."""

import random
from typing import Any, Dict, List, Tuple

# Kickoffs this close together belong to the same slot, e.g. 4:05 and 4:25 PM
SLOT_GAP_SECONDS = 60 * 60
# The last points of a game arrive a bit after it ends
SETTLE_SECONDS = 90
SHOW_SECONDS = 60
SHOW_SECONDS_UNCHANGED = 30
PREVIEW_SECONDS = 15


def group_slots(games: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Games ({kickoff, done}) grouped by kickoff time."""
    slots: List[List[Dict[str, Any]]] = []
    for game in sorted(games, key=lambda g: g["kickoff"]):
        if slots and game["kickoff"] - slots[-1][0]["kickoff"] <= SLOT_GAP_SECONDS:
            slots[-1].append(game)
        else:
            slots.append([game])
    return slots


class SlotWatcher:
    """Reports once when all games of a slot are over."""

    def __init__(self):
        self.scope: Any = None
        self.reported: set = set()
        self.finished_at: Dict[float, float] = {}

    def check(self, scope: Any, games: List[Dict[str, Any]], now: float) -> bool:
        """True if a slot is due. `scope` is the league and week: slots that were already over when it starts don't count."""
        if not games:
            return False
        done = {slot[0]["kickoff"] for slot in group_slots(games) if all(g["done"] for g in slot)}
        if scope != self.scope:
            self.scope = scope
            self.reported = done
            self.finished_at = {}
            return False
        self.finished_at = {key: self.finished_at.get(key, now) for key in done - self.reported}
        due = {key for key, finished in self.finished_at.items() if now - finished >= SETTLE_SECONDS}
        self.reported |= due
        return bool(due)


def is_regular_season(league: Dict[str, Any], week: int) -> bool:
    """Whether the week is before the playoffs of this league. False if the league doesn't say when they start."""
    settings = league.get("settings") or {}
    start = int(settings.get("playoff_week_start") or 0)
    return int(settings.get("start_week") or 1) <= week < start


def playoff_cutoff(league: Dict[str, Any], teams_count: int) -> int:
    """The last rank that makes the playoffs, 0 if a line there would be wrong or pointless."""
    settings = league.get("settings") or {}
    if int(settings.get("divisions") or 0) > 1:
        return 0  # Division winners can get in from below the line
    cutoff = int(settings.get("playoff_teams") or 0)
    return cutoff if cutoff < teams_count else 0  # Everyone gets in


def _ranked(rows: Dict[int, Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    """Most wins first (a tie is half a win), then most points."""
    order = sorted(rows, key=lambda rid: (-(rows[rid]["wins"] + rows[rid]["ties"] / 2), -rows[rid]["points"], rid))
    return {rid: {**rows[rid], "rank": rank} for rank, rid in enumerate(order, start=1)}


def official_table(rosters: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    """The standings of the platform by roster id."""
    rows = {}
    for roster in rosters:
        s = roster.get("settings") or {}
        rows[roster["roster_id"]] = {
            "wins": int(s.get("wins") or 0),
            "losses": int(s.get("losses") or 0),
            "ties": int(s.get("ties") or 0),
            "points": round(float(s.get("fpts") or 0) + float(s.get("fpts_decimal") or 0) / 100, 2),
        }
    return _ranked(rows)


def live_table(
    official: Dict[int, Dict[str, Any]], matchups: List[Dict[str, Any]], league: Dict[str, Any], week: int
) -> Dict[int, Dict[str, Any]]:
    """The official standings plus the current scores of this week."""
    settings = league.get("settings") or {}
    has_median = bool(settings.get("league_average_match"))
    weeks = week - int(settings.get("start_week") or 1) + 1
    games = max((r["wins"] + r["losses"] + r["ties"] for r in official.values()), default=0)
    if games >= weeks * (2 if has_median else 1):
        return official  # The platform has already counted this week

    rows = {rid: dict(row) for rid, row in official.items()}
    points = {m["roster_id"]: float(m.get("points") or 0) for m in matchups if m.get("roster_id") in rows}

    def add_result(rid: int, own: float, other: float):
        rows[rid]["wins" if own > other else "losses" if own < other else "ties"] += 1

    pairs: Dict[Any, List[int]] = {}
    for m in matchups:
        if m.get("matchup_id") is not None and m.get("roster_id") in rows:
            pairs.setdefault(m["matchup_id"], []).append(m["roster_id"])
    for pair in pairs.values():
        # Not started yet: 0-0 isn't a tie
        if len(pair) == 2 and any(points[rid] for rid in pair):
            add_result(pair[0], points[pair[0]], points[pair[1]])
            add_result(pair[1], points[pair[1]], points[pair[0]])
    if has_median and any(points.values()):
        scores = sorted(points.values())
        middle = len(scores) // 2
        median = scores[middle] if len(scores) % 2 else (scores[middle - 1] + scores[middle]) / 2
        for rid, own in points.items():
            add_result(rid, own, median)
    for rid, own in points.items():
        rows[rid]["points"] = round(rows[rid]["points"] + own, 2)
    return _ranked(rows)


def standings_message(
    before: Dict[int, Dict[str, Any]],
    after: Dict[int, Dict[str, Any]],
    teams: Dict[int, Dict[str, Any]],
    week: int,
    cutoff: int,
) -> Dict[str, Any]:
    """What the overlay needs to animate from one table to the other."""
    rows = []
    for rid, row in sorted(after.items(), key=lambda item: item[1]["rank"]):
        team = teams.get(rid) or {}
        rows.append({
            "roster_id": rid,
            "team_name": team.get("team_name") or f"Team {rid}",
            "color_accent": team.get("color_accent") or "#94a3b8",
            "is_user_team": bool(team.get("is_user_team")),
            "before": before.get(rid, row),
            "after": row,
        })
    moved = any(row["before"]["rank"] != row["after"]["rank"] for row in rows)
    return {
        "week": week,
        "playoff_cutoff": cutoff,
        "duration_seconds": SHOW_SECONDS if moved else SHOW_SECONDS_UNCHANGED,
        "rows": rows,
    }


def simulated_tables(roster_ids: List[int], week: int = 12) -> Tuple[Dict[int, Dict[str, Any]], Dict[int, Dict[str, Any]]]:
    """A made-up season up to this week, to see the table at any time. At least two teams swap places."""
    league = {"settings": {"start_week": 1}}
    table = official_table([{"roster_id": rid} for rid in roster_ids])
    before = table
    for current in range(1, week + 1):
        before = table
        shuffled = random.sample(roster_ids, len(roster_ids))
        table = live_table(table, [
            {"roster_id": rid, "matchup_id": i // 2, "points": round(random.uniform(85, 150), 2)}
            for i, rid in enumerate(shuffled)
        ], league, current)
    if len(roster_ids) > 1 and all(before[rid]["rank"] == table[rid]["rank"] for rid in roster_ids):
        return simulated_tables(roster_ids, week)
    return before, table
