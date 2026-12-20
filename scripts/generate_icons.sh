#!/bin/bash
# Renders static/app_icon.svg, the source of the logo, into all icon files of the app.
# Needs a Mac with: brew install librsvg imagemagick
set -euo pipefail
cd "$(dirname "$0")/.."

TEMP="$(mktemp -d)"
trap 'rm -rf "$TEMP"' EXIT
render() { rsvg-convert -w "$1" -h "$1" static/app_icon.svg -o "$2"; }

ICONSET="$TEMP/AppIcon.iconset"
mkdir "$ICONSET"
for SIZE in 16 32 128 256 512; do
    render "$SIZE" "$ICONSET/icon_${SIZE}x${SIZE}.png"
    render "$((SIZE * 2))" "$ICONSET/icon_${SIZE}x${SIZE}@2x.png"
done
iconutil -c icns "$ICONSET" -o AppIcon.icns

for SIZE in 16 24 32 48 64 256; do
    render "$SIZE" "$TEMP/$SIZE.png"
done
magick "$TEMP"/{16,24,32,48,64,256}.png desktop/icons/icon.ico

render 512 static/app_icon.png
cp static/app_icon.png desktop/icons/icon.png
cp static/app_icon.png desktop/ui/icon.png
