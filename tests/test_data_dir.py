import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestDataDir(unittest.TestCase):
    """The Mac app keeps changing files outside of its signed bundle (HUD_DATA_DIR)."""

    def load_config(self, data_dir):
        code = (
            "import json, src.config as c;"
            "print(json.dumps([str(c.PLAYERS_CACHE_FILE), c.TEAM_NAME, c.PLAYERS_CACHE_FILE.stat().st_mtime]))"
        )
        env = {k: v for k, v in os.environ.items() if k != "TEAM_NAME"}
        env["HUD_DATA_DIR"] = str(data_dir)
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
        return json.loads(out.stdout)

    def test_cache_and_env_come_from_the_data_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "NFL Fantasy HUD"
            cache, team_name, mtime = self.load_config(data_dir)
            self.assertEqual(cache, str(data_dir / "players_cache.json"))
            self.assertEqual(team_name, "", "the .env of the repository must not be used")
            self.assertEqual(mtime, 0, "the bundled player list must count as outdated")

            # A second start keeps what is there
            (data_dir / "players_cache.json").write_text("{}")
            (data_dir / ".env").write_text("TEAM_NAME=Testers\n")
            _, team_name, _ = self.load_config(data_dir)
            self.assertEqual(team_name, "Testers")
            self.assertEqual((data_dir / "players_cache.json").read_text(), "{}")


if __name__ == "__main__":
    unittest.main()
