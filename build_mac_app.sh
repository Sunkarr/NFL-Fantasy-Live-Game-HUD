#!/bin/bash
# ==============================================================================
# NFL Fantasy Live Game HUD — Mac App Build
# Builds "NFL Fantasy HUD.app" for Apple Silicon from the Tauri app in desktop/
# ==============================================================================

set -e

APP_NAME="NFL Fantasy HUD"
BUNDLE_DIR="${APP_NAME}.app"
CONTENTS_DIR="${BUNDLE_DIR}/Contents"
MACOS_DIR="${CONTENTS_DIR}/MacOS"
RESOURCES_DIR="${CONTENTS_DIR}/Resources"

# 1. Terminate running instances before building (SKIP_INSTALL=1 only builds the bundle: it leaves
#    running instances and /Applications alone)
if [ -z "${SKIP_INSTALL:-}" ]; then
    echo "🔍 Checking for running instances of ${APP_NAME}..."
    pkill -f "${APP_NAME}" 2>/dev/null || true
    sleep 0.5
fi

# 2. Version: VERSION is maintained by scripts/release.sh, the build number is the number of commits.
#    Builds that aren't exactly the tagged release also carry their commit, shown in the Credits tab.
cd "$(dirname "$0")"
APP_VERSION="$(tr -d '[:space:]' < VERSION)"
BUILD_NUMBER="$(git rev-list --count HEAD 2>/dev/null || echo 1)"
DIRTY="$(git status --porcelain -uno -- . ':!data/players_cache.json' 2>/dev/null || true)"
DEV_COMMIT=""
if [ -n "$DIRTY" ] || ! git tag --points-at HEAD 2>/dev/null | grep -qx "v${APP_VERSION}"; then
    DEV_COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)${DIRTY:+-dirty}"
fi

echo "🔨 Building macOS App: ${APP_NAME} (v${APP_VERSION}, build ${BUILD_NUMBER}${DEV_COMMIT:+, dev ${DEV_COMMIT}})..."

# Clean old build
rm -rf "${BUNDLE_DIR}"
mkdir -p "${MACOS_DIR}" "${RESOURCES_DIR}"

# Copy App Icon if available
if [ -f "AppIcon.icns" ]; then
    cp "AppIcon.icns" "${RESOURCES_DIR}/AppIcon.icns"
fi

# Bundle the backend with its own Python. Data that changes goes to
# ~/Library/Application Support/NFL Fantasy HUD, data/ only holds the initial player list.
echo "🐍 Bundling backend and Python runtime..."
BACKEND_DIR="${RESOURCES_DIR}/backend"
mkdir -p "${BACKEND_DIR}/data"
cp -R main.py VERSION src static "${BACKEND_DIR}/"
cp data/players_cache.json "${BACKEND_DIR}/data/"
rm "${BACKEND_DIR}/static/admin.html"  # Only for development
find "${BACKEND_DIR}" \( -name __pycache__ -o -name .DS_Store \) -prune -exec rm -rf {} +
scripts/build_python_runtime.sh "${RESOURCES_DIR}/python"
"${RESOURCES_DIR}/python/bin/python3" -E -s -m compileall -q --invalidation-mode unchecked-hash \
    -s "${RESOURCES_DIR}" "${BACKEND_DIR}"

# Compile the app. custom-protocol: without it Tauri builds for development and replaces the Dock icon
PATH="$HOME/.cargo/bin:$PATH" MACOSX_DEPLOYMENT_TARGET=11.0 \
    HUD_BUILD_NUMBER="${BUILD_NUMBER}" HUD_DEV_COMMIT="${DEV_COMMIT}" \
    cargo build --release --locked --manifest-path desktop/Cargo.toml --features tauri/custom-protocol
cp desktop/target/release/nfl-fantasy-hud "${MACOS_DIR}/${APP_NAME}"

# Create Info.plist (Regular macOS app with Dock icon and Dock menu)
cat << PLIST > "${CONTENTS_DIR}/Info.plist"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>${APP_NAME}</string>
    <key>CFBundleIdentifier</key>
    <string>com.nflfantasy.livehud</string>
    <key>CFBundleName</key>
    <string>${APP_NAME}</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>${APP_VERSION}</string>
    <key>CFBundleVersion</key>
    <string>${BUILD_NUMBER}</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>LSMinimumSystemVersion</key>
    <string>11.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSAppTransportSecurity</key>
    <dict>
        <key>NSAllowsLocalNetworking</key>
        <true/>
    </dict>
</dict>
</plist>
PLIST

chmod +x "${MACOS_DIR}/${APP_NAME}"

# Ad-hoc sign app bundle for local execution
codesign -s - --force --deep "${BUNDLE_DIR}"
codesign --verify --deep --strict "${BUNDLE_DIR}"

echo "✅ App bundle created successfully: ${BUNDLE_DIR} (v${APP_VERSION})"

# Automatically sync to /Applications if installed there (e.g. pinned in macOS Dock)
if [ -z "${SKIP_INSTALL:-}" ] && [ -d "/Applications/${APP_NAME}.app" ]; then
    echo "🔄 Updating installed app in /Applications/${APP_NAME}.app..."
    rm -rf "/Applications/${APP_NAME}.app"
    cp -R "${BUNDLE_DIR}" "/Applications/${APP_NAME}.app"
    echo "✅ /Applications/${APP_NAME}.app updated successfully!"
fi

echo "🚀 You can launch it with: open \"${BUNDLE_DIR}\""
