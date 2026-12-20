#!/bin/bash
# Packages "NFL Fantasy HUD.app" as NFL-Fantasy-HUD.app.tar.gz, the update that installed Mac apps download.
# Run it after build_mac_app.sh or create_dmg.sh. On Windows the installer itself is the update.
# scripts/sign_updates.sh then signs both.
set -euo pipefail
cd "$(dirname "$0")/.."

APP="NFL Fantasy HUD.app"
ARCHIVE="NFL-Fantasy-HUD.app.tar.gz"
VERSION="$(tr -d '[:space:]' < VERSION)"
BUNDLED="$(/usr/libexec/PlistBuddy -c "Print CFBundleShortVersionString" "$APP/Contents/Info.plist")"
[ "$BUNDLED" = "$VERSION" ] || { echo "Error: $APP is version $BUNDLED, expected $VERSION" >&2; exit 1; }

# No extended attributes: they would become extra files in the app and break its signature
rm -f "$ARCHIVE"
COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata -czf "$ARCHIVE" "$APP"

CHECK="$(mktemp -d)"
trap 'rm -rf "$CHECK"' EXIT
tar -xzf "$ARCHIVE" -C "$CHECK"
codesign --verify --deep --strict "$CHECK/$APP"
echo "✅ Update packaged: $ARCHIVE (v$VERSION)"
