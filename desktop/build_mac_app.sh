#!/bin/bash
# Builds the prototype as "NFL Fantasy HUD Prototype.app" in the repository. Leaves the Swift app alone.
set -euo pipefail
cd "$(dirname "$0")/.."

NAME="NFL Fantasy HUD Prototype"
APP="$NAME.app"
RESOURCES="$APP/Contents/Resources"
PATH="$HOME/.cargo/bin:$PATH"

# custom-protocol: without it Tauri builds for development and replaces the Dock icon
cargo build --release --locked --manifest-path desktop/Cargo.toml --features tauri/custom-protocol

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$RESOURCES/backend/data"
cp desktop/target/release/nfl-fantasy-hud "$APP/Contents/MacOS/"
cp AppIcon.icns "$RESOURCES/"
cp -R main.py VERSION src static "$RESOURCES/backend/"
cp data/players_cache.json "$RESOURCES/backend/data/"
find "$RESOURCES/backend" \( -name __pycache__ -o -name .DS_Store \) -prune -exec rm -rf {} +
scripts/build_python_runtime.sh "$RESOURCES/python"

cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key><string>nfl-fantasy-hud</string>
    <key>CFBundleIdentifier</key><string>com.nflfantasy.livehud.prototype</string>
    <key>CFBundleName</key><string>$NAME</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>$(tr -d '[:space:]' < VERSION)</string>
    <key>CFBundleVersion</key><string>$(git rev-list --count HEAD)</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>LSMinimumSystemVersion</key><string>11.0</string>
    <key>NSHighResolutionCapable</key><true/>
    <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict>
</plist>
PLIST

codesign -s - --force --deep "$APP"
codesign --verify --deep --strict "$APP"
echo "Built $APP"
