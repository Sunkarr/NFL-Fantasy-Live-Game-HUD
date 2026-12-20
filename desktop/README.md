# The app shell

A [Tauri](https://tauri.app) app for macOS and Windows. It starts the Python backend, shows its overlay above everything
else and has the settings window (`ui/`).

- `main.rs`: start, settings, and what happens on changes
- `backend.rs`: finds, starts and stops the backend. It ends with the app, also after a crash.
- `overlay.rs`: the HUD window. On macOS it is turned into an `NSPanel` after Tauri created it: a plain window would only
  be above other apps in fullscreen if the app had no Dock icon.
- `menu.rs`: tray menu, and the menu bar on macOS
- `settings_window.rs`: the window and the commands it can call
- `update.rs`: installs updates

Settings, player list, `backend.log` and an optional `.env` are in `~/Library/Application Support/NFL Fantasy HUD`, on
Windows in `%APPDATA%\NFL Fantasy HUD`.

## Run it

Create `.venv` once with `../run_backend.sh`. Then, with the installed app closed:

```bash
cargo run
```

`PORT=8091 cargo run` uses another port, to run next to the installed app. `../build_mac_app.sh` builds the Mac app.

## Updates

The settings page asks the GitHub API for the latest release and shows its text. `update.rs` then installs the update with
Tauri's updater: it reads `latest.json` of the release, downloads the update and checks its signature. On macOS that is
`NFL-Fantasy-HUD.app.tar.gz`, which replaces the app. On Windows it is the installer, which runs without questions and
starts the new app. If that fails, for example because the Mac app runs from the DMG, the page offers the download.

`.github/workflows/release.yml` builds both systems and only then publishes them together. `../scripts/sign_updates.sh`
signs the updates and writes `latest.json`.

The tag `preview` publishes test builds as a prerelease, which the website links until there is a finished release. Installed
apps don't offer it. To renew it: `git tag -f preview && git push -f origin preview`.

Updates are signed with a key of their own, which has nothing to do with Apple. The public key is in `tauri.conf.json`,
the private one in `~/.tauri/nfl-fantasy-hud.key` and in the GitHub Actions secret `TAURI_SIGNING_PRIVATE_KEY`. It must
never get into the repository. **Keep a backup:** installed apps only accept updates signed with this key, so without it
everybody has to download the app again by hand.

## Windows

`../scripts/build_windows_app.sh` builds `NFL-Fantasy-HUD-Windows-Setup.exe`. It only runs on Windows, usually in
`.github/workflows/windows.yml`: start that by hand or push a branch whose name starts with `windows`, then download the
artifact `windows`. The workflow also installs the app, updates it while it runs, and uninstalls it.

The installer needs no administrator and puts the app into `%LOCALAPPDATA%\NFL Fantasy HUD`. It isn't signed for Windows,
so SmartScreen warns. `windows/installer-hooks.nsh` waits until the backend has released its files.

To check by hand: the HUD above a fullscreen stream, clicks, fading, sound, screens with different scaling, and whether
opening the app again shows the settings.
