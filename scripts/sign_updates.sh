#!/bin/bash
# Signs the updates for installed apps and writes latest.json, which tells them version, addresses and signatures.
# Needs NFL-Fantasy-HUD.app.tar.gz and NFL-Fantasy-HUD-Windows-Setup.exe in the repository folder; all three files
# belong to the GitHub release. The argument is a file with the release notes.
#
# The key comes from TAURI_SIGNING_PRIVATE_KEY (GitHub Actions) or TAURI_SIGNING_PRIVATE_KEY_PATH, see desktop/README.md.
set -euo pipefail
NOTES="$(cat "${1:?usage: scripts/sign_updates.sh <release notes file>}")"
cd "$(dirname "$0")/.."

VERSION="$(tr -d '[:space:]' < VERSION)"
rm -f latest.json
for FILE in NFL-Fantasy-HUD.app.tar.gz NFL-Fantasy-HUD-Windows-Setup.exe; do
    [ -f "$FILE" ] || { echo "Error: $FILE is missing" >&2; exit 1; }
    rm -f "$FILE.sig"
    npx --yes @tauri-apps/cli@2.13.1 signer sign --app-version "$VERSION" "$FILE" > /dev/null
done

VERSION="$VERSION" NOTES="$NOTES" python3 - << 'PY'
import json, os
from datetime import datetime, timezone

version = os.environ["VERSION"]
address = f"https://github.com/Sunkarr/NFL-Fantasy-Live-Game-HUD/releases/download/v{version}"


def update(name):
    with open(f"{name}.sig") as file:
        return {"url": f"{address}/{name}", "signature": file.read().strip()}


with open("latest.json", "w", encoding="utf-8") as file:
    json.dump({
        "version": version,
        "notes": os.environ["NOTES"],
        "pub_date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platforms": {
            "darwin-aarch64": update("NFL-Fantasy-HUD.app.tar.gz"),
            "windows-x86_64": update("NFL-Fantasy-HUD-Windows-Setup.exe"),
        },
    }, file, indent=2)
PY
echo "✅ Updates signed, latest.json written (v$VERSION)"
