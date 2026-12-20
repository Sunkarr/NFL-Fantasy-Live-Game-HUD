import os
import shutil
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv

# Base directory paths
BASE_DIR = Path(__file__).resolve().parent.parent
# The Mac app sets HUD_DATA_DIR, because its bundle is signed and must not change.
# Run from the repository, data/ and .env are used as they are.
_data_dir = os.getenv("HUD_DATA_DIR")
DATA_DIR = Path(_data_dir).expanduser() if _data_dir else BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = STATIC_DIR
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Load environment variables
ENV_FILE = (DATA_DIR if _data_dir else BASE_DIR) / ".env"
if ENV_FILE.exists():
    load_dotenv(ENV_FILE)
elif not _data_dir:
    load_dotenv()


def get_current_nfl_season() -> str:
    """Calculate current NFL season year dynamically based on the NFL calendar (March to Feb)."""
    now = datetime.now()
    return str(now.year if now.month >= 3 else now.year - 1)


# Always active dynamic current season
CURRENT_SEASON = get_current_nfl_season()

# Fantasy Platform Configuration ('sleeper' or 'espn')
FANTASY_PLATFORM = os.getenv("FANTASY_PLATFORM", "sleeper").strip().lower()

# Sleeper League Configuration (supports LEAGUE_ID and SLEEPER_LEAGUE_ID)
LEAGUE_ID = os.getenv("LEAGUE_ID", os.getenv("SLEEPER_LEAGUE_ID", "1390344846723543040"))
TEAM_NAME = os.getenv("TEAM_NAME", "")
SEASON = (os.getenv("SEASON") or "").strip() or CURRENT_SEASON
TZ = os.getenv("TZ", "Europe/Berlin")

# ESPN Fantasy Configuration (when FANTASY_PLATFORM == 'espn')
ESPN_LEAGUE_ID = os.getenv("ESPN_LEAGUE_ID", "")
ESPN_SEASON = (os.getenv("ESPN_SEASON") or "").strip() or SEASON
ESPN_S2 = os.getenv("ESPN_S2", "")
ESPN_SWID = os.getenv("ESPN_SWID", "")

# Server & Poller Configuration
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "5.0"))
POLL_INTERVAL_SECONDS = POLL_INTERVAL
HIGHLIGHT_THRESHOLD = float(os.getenv("HIGHLIGHT_THRESHOLD", "5.0"))
HIGHLIGHT_DISPLAY_SECONDS = int(os.getenv("HIGHLIGHT_DISPLAY_SECONDS", "6"))

# File paths
PLAYERS_CACHE_FILE = DATA_DIR / "players_cache.json"


def seed_players_cache(bundled: Path = BASE_DIR / "data" / "players_cache.json"):
    """Start with the bundled player list, so that the first launch also works while Sleeper is unreachable."""
    if PLAYERS_CACHE_FILE.exists() or not bundled.exists():
        return
    shutil.copyfile(bundled, PLAYERS_CACHE_FILE)
    # The list is as old as the release: mark it as outdated so that it gets refreshed
    os.utime(PLAYERS_CACHE_FILE, (0, 0))


seed_players_cache()

# Optional custom team color overrides (empty by default, assigned dynamically via DEFAULT_PALETTE)
MANAGER_COLORS = {}

COLOR_FREE_AGENT = "#94a3b8"  # Slate Gray for Free Agents / Unowned players

# Dynamic broadcast neon palette assigned deterministically by roster order
DEFAULT_PALETTE = [
    "#00f0ff",  # 1. Electric Cyan (Signature User Color)
    "#ff00aa",  # 2. Neon Hot Pink / Fuchsia
    "#a855f7",  # 3. Electric Purple
    "#ffaa00",  # 4. Electric Amber / Gold
    "#00e676",  # 5. Neon Spring Green
    "#ef4444",  # 6. Cardinal Red
    "#387aff",  # 7. Royal Azure Blue
    "#a3e635",  # 8. Electric Lime
    "#ff6b00",  # 9. Blaze Orange
    "#00f5d4",  # 10. Seafoam Mint
    "#e024c3",  # 11. Deep Magenta
    "#6366f1",  # 12. Electric Indigo
    "#facc15",  # 13. Cyber Yellow
    "#f43f8e",  # 14. Rose Quartz Pink
    "#14b8a6",  # 15. Bright Teal
    "#94a3b8",  # 16. Slate Gray
]
