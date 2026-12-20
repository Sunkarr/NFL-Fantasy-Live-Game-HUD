"""NFL Fantasy Live Game HUD Package."""
from pathlib import Path

# VERSION is maintained by scripts/release.sh
_version_file = Path(__file__).resolve().parent.parent / "VERSION"
__version__ = _version_file.read_text().strip() if _version_file.exists() else "unknown"
