#!/bin/bash
# Versioning of NFL Fantasy HUD. VERSION is the only place where the version is written by hand or script;
# build_mac_app.sh puts it into the app and the backend reads it. The build number is the number of git commits.
#
#   scripts/release.sh               Show the current version and the one a release would get
#   scripts/release.sh auto          Release; the bump follows from the "Unreleased" changelog sections:
#                                      Breaking -> major, Added/Changed/Removed -> minor, Fixed -> patch.
#                                      The first release (from 0.0.0) is always 1.0.0
#   scripts/release.sh patch|minor|major|X.Y.Z    Release with an explicit bump or version
#
# A release updates VERSION and CHANGELOG.md, commits both and creates the tag vX.Y.Z.
# It never pushes and doesn't build.
set -euo pipefail
cd "$(dirname "$0")/.."

fail() { echo "Error: $*" >&2; exit 1; }

CURRENT="$(tr -d '[:space:]' < VERSION)"
[[ "$CURRENT" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "VERSION contains '$CURRENT', expected X.Y.Z"
grep -q '^## \[Unreleased\]$' CHANGELOG.md || fail "CHANGELOG.md has no '## [Unreleased]' heading"
UNRELEASED="$(awk '/^## /{inside = ($0 == "## [Unreleased]"); next} inside' CHANGELOG.md)"

# Sections that have at least one entry
SECTIONS="$(awk '/^### /{section = $2} /^- /{print section}' <<< "$UNRELEASED" | sort -u)"
UNKNOWN="$(grep -vxE 'Breaking|Added|Changed|Removed|Fixed' <<< "$SECTIONS" | grep . || true)"
[ -z "$UNKNOWN" ] || fail "unknown changelog section(s): $UNKNOWN"

if grep -qx Breaking <<< "$SECTIONS"; then AUTO=major
elif grep -qxE 'Added|Changed|Removed' <<< "$SECTIONS"; then AUTO=minor
elif grep -qx Fixed <<< "$SECTIONS"; then AUTO=patch
else AUTO=none
fi
# The first release is 1.0.0, whatever the changelog says
if [ "$CURRENT" = 0.0.0 ] && [ "$AUTO" != none ]; then AUTO=major; fi

bump() {
    local major minor patch
    IFS=. read -r major minor patch <<< "$CURRENT"
    case "$1" in
        major) echo "$((major + 1)).0.0" ;;
        minor) echo "$major.$((minor + 1)).0" ;;
        patch) echo "$major.$minor.$((patch + 1))" ;;
    esac
}

if [ $# -eq 0 ]; then
    echo "Current version: $CURRENT"
    if [ "$AUTO" = none ]; then echo "Nothing to release: \"Unreleased\" is empty"
    else echo "Next release:    $(bump "$AUTO") ($AUTO)"
    fi
    exit 0
fi
[ $# -eq 1 ] || fail "expected one argument, see the top of this script"
[ "$AUTO" != none ] || fail "nothing to release, \"Unreleased\" in CHANGELOG.md is empty"

case "$1" in
    auto) NEW="$(bump "$AUTO")" ;;
    major|minor|patch) NEW="$(bump "$1")" ;;
    *)
        NEW="$1"
        [[ "$NEW" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] || fail "'$NEW' is not auto, patch, minor, major or X.Y.Z"
        HIGHEST="$(printf '%s\n%s\n' "$CURRENT" "$NEW" | sort -t. -k1,1n -k2,2n -k3,3n | tail -1)"
        [ "$NEW" != "$CURRENT" ] && [ "$HIGHEST" = "$NEW" ] || fail "$NEW is not higher than $CURRENT"
        ;;
esac

[ "$(git branch --show-current)" = main ] || fail "releases are made on main"
# The running backend rewrites the player cache all the time, so it doesn't count as a change
[ -z "$(git status --porcelain -- . ':!data/players_cache.json')" ] || fail "there are uncommitted changes"
! git rev-parse -q --verify "refs/tags/v$NEW" > /dev/null || fail "tag v$NEW already exists"

echo "$NEW" > VERSION
awk -v heading="## [$NEW] - $(date +%Y-%m-%d)" '
    { print }
    $0 == "## [Unreleased]" { print ""; print heading }
' CHANGELOG.md > CHANGELOG.md.tmp
mv CHANGELOG.md.tmp CHANGELOG.md

git add VERSION CHANGELOG.md
git commit -q -m "Release $NEW" -- VERSION CHANGELOG.md
git tag -a "v$NEW" -m "NFL Fantasy HUD $NEW"

echo "Released $NEW locally (commit and tag v$NEW)."
echo "Build:   ./create_dmg.sh"
echo "Publish: git push origin main v$NEW  (GitHub Actions then builds the DMG and the release)"
