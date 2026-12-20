---
name: release
description: Versioning and releases of NFL Fantasy HUD. Use when making a user-visible change to the app or overlay (to add its changelog entry), and when asked to bump the version, make a release, build a release DMG or say which version is next.
---

# Versioning NFL Fantasy HUD

`VERSION` holds the version (X.Y.Z). `build_mac_app.sh` writes it into the app, with the number of git commits
as build number, and the backend reports it at `/health`. Never write a version anywhere else and never edit
`VERSION` by hand. Builds that aren't exactly a tagged commit show "dev" and the commit in the Credits tab.

## With every user-visible change

Add a line to `CHANGELOG.md` under `## [Unreleased]`, written for users, in English. Skip refactorings
and build changes. The section decides the next version:

| Section | Bump | Use for |
| --- | --- | --- |
| `Breaking` | major | Users lose data or settings, or a newer macOS is required |
| `Added`, `Changed`, `Removed` | minor | New or different behavior |
| `Fixed` | patch | Bug fixes only |

`0.0.0` means that nothing has been released yet; the first release is always 1.0.0.
Don't bump the version for single changes; that happens on release.

## Making a release

Only when the user asks for one.

1. The work must be merged into `main`, with a clean working tree (`data/players_cache.json` may be modified).
   `scripts/release.sh` without arguments shows the next version; check the "Unreleased" entries against
   `git log` since the last tag.
2. Run the tests: `.venv/bin/python -m unittest discover tests`
3. Run `scripts/release.sh auto`. It commits `VERSION` and `CHANGELOG.md` and creates the tag `vX.Y.Z`.
   Pass `patch`, `minor`, `major` or `X.Y.Z` only if the user wants a different version.
4. Run `./create_dmg.sh` and test the app. This quits a running app and **replaces
   `/Applications/NFL Fantasy HUD.app`**, if installed.
5. Ask before publishing. Then `git push origin main vX.Y.Z`. The tag makes GitHub Actions build the DMG,
   the Windows installer and the signed updates and publish the GitHub release, with the changelog section as text. Installed apps show that text
   and install the update with one click. This needs the secret `TAURI_SIGNING_PRIVATE_KEY`, see `desktop/README.md`.
   Never replace the key: installed apps would refuse every further update.
6. Check that the release has `NFL-Fantasy-HUD.dmg`, `NFL-Fantasy-HUD.app.tar.gz`,
   `NFL-Fantasy-HUD-Windows-Setup.exe` and `latest.json`.

If a release that isn't pushed yet turns out broken, ask the user before removing its commit and tag.
Once pushed, never move a tag: fix the problem and release a patch.
