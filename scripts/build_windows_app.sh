#!/bin/bash
# Builds the Windows installer NFL-Fantasy-HUD-Windows-Setup.exe: the app, the backend and its own Python.
# Runs on Windows in Git Bash, see .github/workflows/windows.yml. Needs Rust and Node.js.
set -euo pipefail
cd "$(dirname "$0")/.."

# https://github.com/astral-sh/python-build-standalone/releases (checksum: SHA256SUMS of the release)
PYTHON_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20260924/cpython-3.12.14%2B20260924-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
PYTHON_SHA256="c5bf8edfe858c1df9891be498b5bbc8761d383df5b9790658b088fea4870433a"
SETUP="NFL-Fantasy-HUD-Windows-Setup.exe"
OUT="build/windows"

# The same version, build number and commit as in build_mac_app.sh
VERSION="$(tr -d '[:space:]' < VERSION)"
DEV_COMMIT=""
if ! git tag --points-at HEAD | grep -qx "v$VERSION"; then DEV_COMMIT="$(git rev-parse --short HEAD)"; fi

rm -rf "$OUT" "$SETUP"
mkdir -p "$OUT/backend/data"
cp -R main.py VERSION src static "$OUT/backend/"
cp data/players_cache.json "$OUT/backend/data/"
rm "$OUT/backend/static/admin.html"  # Only for development

curl -fsSL --retry 3 -o build/python-windows.tar.gz "$PYTHON_URL"
echo "$PYTHON_SHA256 *build/python-windows.tar.gz" | sha256sum -c -
tar -xzf build/python-windows.tar.gz -C "$OUT"
PY="$OUT/python/python.exe"
"$PY" -E -s -m pip install -q --disable-pip-version-check --no-compile --only-binary=:all: -r requirements.txt
# Parts that the backend doesn't use
rm -rf "$OUT"/python/{include,libs,Scripts,tcl,share} "$OUT"/python/DLLs/{_tkinter.pyd,tcl*.dll,tk*.dll} \
    "$OUT"/python/Lib/{test,idlelib,tkinter,turtledemo,ensurepip,lib2to3} "$OUT"/python/Lib/site-packages/{pip,pip-*}
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
"$PY" -E -s -m compileall -q --invalidation-mode unchecked-hash "$OUT/python/Lib" "$OUT/backend"
"$PY" -E -s -B -c "import fastapi, uvicorn, httptools, websockets, httpx, dotenv, pydantic, requests, ssl, sqlite3"

# Only for this build: Tauri refuses to compile while the resources are missing
cat > "$OUT/tauri.json" << JSON
{
  "version": "$VERSION",
  "mainBinaryName": "NFL Fantasy HUD",
  "bundle": {
    "active": true,
    "targets": ["nsis"],
    "publisher": "Sunkarr",
    "homepage": "https://github.com/Sunkarr/NFL-Fantasy-Live-Game-HUD",
    "resources": { "../$OUT/python": "python", "../$OUT/backend": "backend" },
    "windows": {
      "nsis": {
        "installMode": "currentUser",
        "installerIcon": "icons/icon.ico",
        "installerHooks": "windows/installer-hooks.nsh"
      }
    }
  }
}
JSON
(
    cd desktop
    rm -rf target/release/bundle/nsis
    HUD_BUILD_NUMBER="$(git rev-list --count HEAD)" HUD_DEV_COMMIT="$DEV_COMMIT" \
        npx --yes @tauri-apps/cli@2.13.1 build --ci --bundles nsis --config "../$OUT/tauri.json" -- --locked
)
cp desktop/target/release/bundle/nsis/*-setup.exe "$SETUP"
echo "✅ $SETUP (v$VERSION${DEV_COMMIT:+, dev $DEV_COMMIT})"
