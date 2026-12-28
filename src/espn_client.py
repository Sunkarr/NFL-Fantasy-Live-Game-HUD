"""
NFL Fantasy Live Game HUD — ESPN Fantasy Football API Client
Pulls league settings, members, teams, rosters and weekly matchups from ESPN Fantasy API (v3),
and maps players and scoring rules into the normalized HUD schema for live Sleeper stats polling.
"""

import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .config import (
    ESPN_LEAGUE_ID,
    ESPN_SEASON,
    ESPN_S2,
    ESPN_SWID,
    PLAYERS_CACHE_FILE,
    CURRENT_SEASON,
)

logger = logging.getLogger("src.espn_client")

# Mapping ESPN stat IDs to Sleeper scoring keys (IDs as used by ESPN's scoringItems).
# A single ESPN stat can stand for several Sleeper keys (ESPN has one "FG under 40" item).
ESPN_STAT_MAP: Dict[int, Tuple[str, ...]] = {
    3: ("pass_yd",),        # Passing Yards
    4: ("pass_td",),        # Passing Touchdown
    19: ("pass_2pt",),      # 2-Point Conversion Pass
    20: ("pass_int",),      # Pass Intercepted
    24: ("rush_yd",),       # Rushing Yards
    25: ("rush_td",),       # Rushing Touchdown
    26: ("rush_2pt",),      # 2-Point Conversion Rush
    42: ("rec_yd",),        # Receiving Yards
    43: ("rec_td",),        # Receiving Touchdown
    44: ("rec_2pt",),       # 2-Point Conversion Reception
    53: ("rec",),           # Reception (PPR)
    72: ("fum_lost",),      # Fumble Lost
    74: ("fgm_50p",),       # Field Goal Made 50+ Yards
    77: ("fgm_40_49",),     # Field Goal Made 40-49 Yards
    80: ("fgm_0_19", "fgm_20_29", "fgm_30_39"),  # Field Goal Made under 40 Yards
    85: ("fgmiss",),        # Field Goal Missed
    86: ("xpm",),           # Extra Point Made
    88: ("xpmiss",),        # Extra Point Missed
    89: ("pts_allow_0",),   # D/ST 0 Points Allowed
    90: ("pts_allow_1_6",), # D/ST 1-6 Points Allowed
    91: ("pts_allow_7_13",),   # D/ST 7-13 Points Allowed
    92: ("pts_allow_14_17",),  # D/ST 14-17 Points Allowed
    95: ("int",),           # D/ST Interception
    96: ("fum_rec",),       # D/ST Fumble Recovery
    97: ("blk_kick",),      # D/ST Blocked Kick
    98: ("safe",),          # D/ST Safety
    99: ("sack",),          # D/ST Sack
    101: ("kr_td",),        # Kickoff Return Touchdown
    102: ("pr_td",),        # Punt Return Touchdown
    103: ("def_td",),       # Interception Return Touchdown
    104: ("def_td",),       # Fumble Return Touchdown
}

# ESPN lineup slots that don't count: 20 = Bench, 21 = IR
ESPN_NON_STARTER_SLOTS = (20, 21)


# ESPN's statSourceId
ESPN_ACTUAL = 0
ESPN_PROJECTED = 1


def espn_player_week_points(
    player: Dict[str, Any], scoring_period: int, source: int = ESPN_ACTUAL
) -> Optional[float]:
    """Actual or projected fantasy points of an ESPN player in one scoring period, by the league's rules.

    ESPN computes them itself (`appliedTotal`), so custom scoring rules are always respected.
    Returns None if ESPN sent no such stats for that period (e.g. player hasn't played yet).
    """
    for st in player.get("stats") or []:
        if (
            st.get("scoringPeriodId") == scoring_period
            and st.get("statSourceId") == source
            and st.get("appliedTotal") is not None
        ):
            try:
                return round(float(st["appliedTotal"]), 2)
            except (TypeError, ValueError):
                return None
    return None


# Mapping NFL team city/mascots to standard NFL abbreviations for D/ST
NFL_DST_MAP: Dict[str, str] = {
    "steelers": "PIT", "pittsburgh": "PIT",
    "colts": "IND", "indianapolis": "IND",
    "eagles": "PHI", "philadelphia": "PHI",
    "49ers": "SF", "san francisco": "SF",
    "dolphins": "MIA", "miami": "MIA",
    "vikings": "MIN", "minnesota": "MIN",
    "buccaneers": "TB", "tampa": "TB",
    "chiefs": "KC", "kansas": "KC",
    "chargers": "LAC",
    "cardinals": "ARI", "arizona": "ARI",
    "raiders": "LV", "las vegas": "LV",
    "bengals": "CIN", "cincinnati": "CIN",
    "ravens": "BAL", "baltimore": "BAL",
    "packers": "GB", "green bay": "GB",
    "seahawks": "SEA", "seattle": "SEA",
    "bills": "BUF", "buffalo": "BUF",
    "cowboys": "DAL", "dallas": "DAL",
    "lions": "DET", "detroit": "DET",
    "texans": "HOU", "houston": "HOU",
    "jaguars": "JAX", "jacksonville": "JAX",
    "rams": "LAR",
    "patriots": "NE", "new england": "NE",
    "saints": "NO", "new orleans": "NO",
    "giants": "NYG",
    "jets": "NYJ",
    "broncos": "DEN", "denver": "DEN",
    "bears": "CHI", "chicago": "CHI",
    "browns": "CLE", "cleveland": "CLE",
    "commanders": "WAS", "washington": "WAS",
    "panthers": "CAR", "carolina": "CAR",
    "falcons": "ATL", "atlanta": "ATL",
    "titans": "TEN", "tennessee": "TEN"
}


def normalize_name(name: str) -> str:
    """Normalize athlete name for resilient fuzzy matching."""
    if not name:
        return ""
    n = name.lower().strip()
    # Remove generation suffixes
    n = re.sub(r"\b(sr|jr|iii|ii|iv|v)\b\.?", "", n)
    # Remove punctuation & spaces
    return re.sub(r"[^a-z0-9]", "", n)


class ESPNFantasyClient:
    """
    Asynchronous client for ESPN Fantasy Football API v3.
    Extracts league structure and maps it seamlessly into Sleeper-compatible models.
    """

    def __init__(
        self,
        league_id: str = ESPN_LEAGUE_ID,
        season: str = ESPN_SEASON,
        espn_s2: str = ESPN_S2,
        swid: str = ESPN_SWID,
    ):
        self.league_id = str(league_id).strip()
        self.season = str(season).strip() if (season and str(season).strip() != "auto") else CURRENT_SEASON
        self.espn_s2 = str(espn_s2).strip()
        self.swid = str(swid).strip()
        self.client = httpx.AsyncClient(timeout=10.0)

        # Player matching indexes
        self.espn_id_to_sleeper: Dict[str, str] = {}
        self.name_to_sleeper: Dict[str, str] = {}
        self._load_player_index()

    def _load_player_index(self):
        """Build bidirectional mapping from cached Sleeper NFL players."""
        if not PLAYERS_CACHE_FILE.exists():
            return
        try:
            with open(PLAYERS_CACHE_FILE, "r", encoding="utf-8") as f:
                players = json.load(f)
            for pid, p in players.items():
                if not isinstance(p, dict):
                    continue
                # Index by ESPN Athlete ID
                eid = p.get("espn_id")
                if eid:
                    self.espn_id_to_sleeper[str(eid)] = pid
                # Index by cleaned full name
                fn = p.get("full_name")
                if fn:
                    norm = normalize_name(fn)
                    if norm and norm not in self.name_to_sleeper:
                        self.name_to_sleeper[norm] = pid
            logger.info(
                f"ESPN Player Index ready: {len(self.espn_id_to_sleeper)} by espn_id, "
                f"{len(self.name_to_sleeper)} by normalized name."
            )
        except Exception as e:
            logger.warning(f"Could not load player cache for ESPN client: {e}")

    def update_credentials(
        self,
        league_id: Optional[str] = None,
        season: Optional[str] = None,
        espn_s2: Optional[str] = None,
        swid: Optional[str] = None,
    ):
        """Update active ESPN league parameters dynamically."""
        if league_id is not None:
            self.league_id = str(league_id).strip()
        if season is not None:
            self.season = str(season).strip() if (season and str(season).strip() != "auto") else CURRENT_SEASON
        if espn_s2 is not None:
            self.espn_s2 = str(espn_s2).strip()
        if swid is not None:
            self.swid = str(swid).strip()

    def _get_headers(self) -> Dict[str, str]:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "application/json",
        }
        cookies = []
        if self.espn_s2:
            cookies.append(f"espn_s2={self.espn_s2}")
        if self.swid:
            cookies.append(f"SWID={self.swid}")
        if cookies:
            headers["Cookie"] = "; ".join(cookies)
        return headers

    def map_espn_player_to_sleeper(self, espn_player: Dict[str, Any]) -> str:
        """Resolve ESPN player dictionary to corresponding Sleeper player_id."""
        eid = str(espn_player.get("id", "")).strip()
        if eid and eid in self.espn_id_to_sleeper:
            return self.espn_id_to_sleeper[eid]

        pname = espn_player.get("fullName", "").strip()
        pos_id = espn_player.get("defaultPositionId")

        # Position 16 is Team Defense / Special Teams
        if pos_id == 16:
            p_lower = pname.lower()
            for key, abbr in NFL_DST_MAP.items():
                if key in p_lower:
                    return abbr

        # Match by normalized name
        norm = normalize_name(pname)
        if norm in self.name_to_sleeper:
            return self.name_to_sleeper[norm]

        # Fallback to namespaced ESPN ID if completely unknown
        return f"espn_{eid}" if eid else f"unknown_{pname}"

    async def get_raw_league_data(self, scoring_period: Optional[int] = None) -> Dict[str, Any]:
        """Fetch all required views from ESPN Fantasy API.

        With `scoring_period`, ESPN includes each rostered player's stats and fantasy points
        for that NFL week, and the live matchup scores (mMatchupScore / mScoreboard).
        """
        if not self.league_id:
            return {}
        url = (
            f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{self.season}/"
            f"segments/0/leagues/{self.league_id}"
        )
        params: List[Tuple[str, Any]] = [
            ("view", v) for v in ("mSettings", "mTeam", "mRoster", "mMatchup", "mMatchupScore", "mScoreboard")
        ]
        if scoring_period:
            params.append(("scoringPeriodId", int(scoring_period)))
        try:
            resp = await self.client.get(url, params=params, headers=self._get_headers())
            if resp.status_code == 401:
                logger.error("ESPN API 401 Unauthorized: Private league requires espn_s2 and SWID cookies.")
                return {}
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            logger.error(f"Failed to fetch ESPN league {self.league_id}: {e}")
            return {}

    @staticmethod
    def find_matchup_period(settings: Dict[str, Any], scoring_period: int) -> int:
        """ESPN matchup period that contains an NFL week (playoff rounds can span two weeks)."""
        periods = (settings.get("scheduleSettings") or {}).get("matchupPeriods") or {}
        for mp, weeks in periods.items():
            try:
                if scoring_period in [int(w) for w in (weeks or [])]:
                    return int(mp)
            except (TypeError, ValueError):
                continue
        return scoring_period

    @staticmethod
    def _season_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
        """When the playoffs start and for how many teams, named like in Sleeper."""
        schedule = settings.get("scheduleSettings") or {}
        periods = schedule.get("matchupPeriods") or {}
        last_weeks = periods.get(str(schedule.get("matchupPeriodCount"))) or []
        return {
            "playoff_week_start": max(int(w) for w in last_weeks) + 1 if last_weeks else 0,
            "playoff_teams": int(schedule.get("playoffTeamCount") or 0),
            "divisions": len(schedule.get("divisions") or []),
        }

    @staticmethod
    def _records_before(schedule: List[Dict[str, Any]], matchup_period: int) -> Dict[int, Dict[str, Any]]:
        """Wins, losses, ties and points of each team in the matchup periods before this one."""
        records: Dict[int, Dict[str, Any]] = {}
        for match in schedule:
            if int(match.get("matchupPeriodId") or matchup_period) >= matchup_period:
                continue
            home, away = match.get("home") or {}, match.get("away") or {}
            for side, own, other in (("HOME", home, away), ("AWAY", away, home)):
                if not own.get("teamId"):
                    continue
                record = records.setdefault(int(own["teamId"]), {"wins": 0, "losses": 0, "ties": 0, "fpts": 0.0})
                points, against = float(own.get("totalPoints") or 0), float(other.get("totalPoints") or 0)
                record["fpts"] += points
                if not other.get("teamId"):
                    continue  # Bye
                winner = match.get("winner")
                if winner not in ("HOME", "AWAY", "TIE"):  # Not final yet
                    winner = "TIE" if points == against else side if points > against else "OTHER"
                record["ties" if winner == "TIE" else "wins" if winner == side else "losses"] += 1
        return records

    async def get_league_bundle(
        self, week: int, season: Optional[str] = None
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Fetch ESPN league data and translate into Sleeper-compatible structures:
        Returns (league_info, users, rosters, raw_matchups).
        """
        if season:
            self.season = str(season).strip() if (season and str(season).strip() != "auto") else CURRENT_SEASON
        elif not self.season:
            self.season = CURRENT_SEASON

        # Re-index if player cache was refreshed
        if not self.name_to_sleeper and PLAYERS_CACHE_FILE.exists():
            self._load_player_index()

        raw = await self.get_raw_league_data(week or None)
        if not raw:
            return {}, [], [], []

        settings = raw.get("settings", {})
        members = raw.get("members", [])
        teams = raw.get("teams", [])
        schedule = raw.get("schedule", [])
        current_period = raw.get("scoringPeriodId") or week
        target_week = int(week or current_period or 1)

        # 1. League Info & Scoring Settings
        scoring_settings: Dict[str, float] = {}
        for item in settings.get("scoringSettings", {}).get("scoringItems", []):
            sid = item.get("statId")
            pts = item.get("points")
            if sid in ESPN_STAT_MAP and pts is not None:
                for key in ESPN_STAT_MAP[sid]:
                    scoring_settings[key] = float(pts)

        league_info = {
            "league_id": str(self.league_id),
            "name": settings.get("name", "ESPN Fantasy League"),
            "total_rosters": len(teams),
            "season": str(self.season),
            "status": "in_season",
            "scoring_settings": scoring_settings,
            "settings": self._season_settings(settings),
        }

        # 2. Users (Members)
        members_map: Dict[str, Dict[str, Any]] = {}
        users: List[Dict[str, Any]] = []
        for m in members:
            mid = str(m.get("id", ""))
            first = m.get("firstName", "")
            last = m.get("lastName", "")
            dname = m.get("displayName") or f"{first} {last}".strip() or f"Manager {mid}"
            user_dict = {
                "user_id": mid,
                "display_name": dname,
                "avatar": None,
                "metadata": {"team_name": dname},
            }
            members_map[mid] = user_dict
            users.append(user_dict)

        # 3. Rosters & Teams
        records = self._records_before(schedule, self.find_matchup_period(settings, target_week))
        rosters: List[Dict[str, Any]] = []
        team_starters_map: Dict[int, List[str]] = {}
        team_players_map: Dict[int, List[str]] = {}
        team_points_map: Dict[int, Dict[str, float]] = {}
        team_projected_map: Dict[int, Dict[str, float]] = {}

        for t in teams:
            tid = int(t.get("id", 0))
            owner_id = str(t.get("primaryOwner") or (t.get("owners", [""])[0] if t.get("owners") else f"owner_{tid}"))
            t_name = t.get("name") or f"{t.get('location', '')} {t.get('nickname', '')}".strip() or f"Team {tid}"
            logo_url = t.get("logo")

            # Extract roster players and active starters
            entries = t.get("roster", {}).get("entries", [])
            all_players: List[str] = []
            starters: List[str] = []
            points: Dict[str, float] = {}
            projected: Dict[str, float] = {}

            for entry in entries:
                p_obj = entry.get("playerPoolEntry", {}).get("player", {})
                slot_id = entry.get("lineupSlotId", 20)
                sleeper_id = self.map_espn_player_to_sleeper(p_obj)
                all_players.append(sleeper_id)

                if slot_id not in ESPN_NON_STARTER_SLOTS:
                    starters.append(sleeper_id)

                week_pts = espn_player_week_points(p_obj, target_week)
                if week_pts is not None:
                    points[sleeper_id] = week_pts
                week_proj = espn_player_week_points(p_obj, target_week, ESPN_PROJECTED)
                if week_proj is not None:
                    projected[sleeper_id] = week_proj

            team_starters_map[tid] = starters
            team_points_map[tid] = points
            team_projected_map[tid] = projected
            team_players_map[tid] = all_players

            # If user exists in members, attach team name
            if owner_id in members_map:
                members_map[owner_id]["metadata"]["team_name"] = t_name
                if logo_url and not members_map[owner_id]["avatar"]:
                    members_map[owner_id]["avatar"] = logo_url

            rosters.append({
                "roster_id": tid,
                "owner_id": owner_id,
                "league_id": str(self.league_id),
                "players": all_players,
                "starters": starters,
                "settings": records.get(tid, {}),
                "metadata": {
                    "team_name": t_name,
                    "avatar": logo_url,
                },
            })

        # 4. Weekly Matchups
        matchup_period = self.find_matchup_period(settings, target_week)
        raw_matchups: List[Dict[str, Any]] = []
        matchup_idx = 1

        for match in schedule:
            if match.get("matchupPeriodId") != matchup_period:
                continue

            m_id = match.get("id", matchup_idx)
            matchup_idx += 1

            for side in ("home", "away"):
                team_data = match.get(side) or {}
                if not team_data.get("teamId"):
                    continue
                tid = int(team_data["teamId"])
                raw_matchups.append(
                    self._build_matchup_entry(
                        tid, m_id, team_data, target_week,
                        team_starters_map.get(tid, []),
                        team_players_map.get(tid, []),
                        team_points_map.get(tid, {}),
                        team_projected_map.get(tid, {}),
                    )
                )

        logger.info(
            f"Successfully processed ESPN league '{league_info['name']}': "
            f"{len(rosters)} teams, {len(raw_matchups)} matchup entries for Week {target_week} (matchup period {matchup_period})."
        )
        return league_info, users, rosters, raw_matchups

    def _build_matchup_entry(
        self,
        tid: int,
        matchup_id: Any,
        team_data: Dict[str, Any],
        scoring_period: int,
        starters: List[str],
        players: List[str],
        players_points: Dict[str, float],
        players_projected: Dict[str, float],
    ) -> Dict[str, Any]:
        """One team's side of a matchup, in the shape of a Sleeper matchup entry."""
        starters = list(starters)
        players = list(players)
        players_points = dict(players_points)
        players_projected = dict(players_projected)

        # The lineup of the matchup itself is the most accurate for this week (mMatchupScore).
        live_entries = (team_data.get("rosterForCurrentScoringPeriod") or {}).get("entries") or []
        if live_entries:
            starters, players = [], []
            for entry in live_entries:
                p_obj = (entry.get("playerPoolEntry") or {}).get("player") or {}
                sleeper_id = self.map_espn_player_to_sleeper(p_obj)
                players.append(sleeper_id)
                if entry.get("lineupSlotId", 20) not in ESPN_NON_STARTER_SLOTS:
                    starters.append(sleeper_id)
                week_pts = espn_player_week_points(p_obj, scoring_period)
                if week_pts is None and (entry.get("playerPoolEntry") or {}).get("appliedStatTotal") is not None:
                    week_pts = round(float(entry["playerPoolEntry"]["appliedStatTotal"]), 2)
                if week_pts is not None:
                    players_points[sleeper_id] = week_pts
                week_proj = espn_player_week_points(p_obj, scoring_period, ESPN_PROJECTED)
                if week_proj is not None:
                    players_projected[sleeper_id] = week_proj

        week_points = round(sum(players_points.get(pid, 0.0) for pid in starters), 2)

        # Playoff rounds can span several weeks: add what the team scored in the earlier weeks.
        earlier = 0.0
        for period, pts in (team_data.get("pointsByScoringPeriod") or {}).items():
            try:
                if int(period) < scoring_period:
                    earlier += float(pts or 0.0)
            except (TypeError, ValueError):
                continue
        total = round(earlier + week_points, 2)

        # No player points at all (e.g. ESPN sent no stats): fall back to ESPN's team total.
        if not players_points:
            total = float(team_data.get("totalPointsLive") or team_data.get("totalPoints") or 0.0)

        return {
            "roster_id": tid,
            "matchup_id": matchup_id,
            "starters": starters,
            "players": players,
            "points": total,
            "players_points": players_points,
            "players_projected": players_projected,
        }
