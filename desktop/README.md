# The app shell

A [Tauri](https://tauri.app) app for macOS and Windows. It starts the Python backend, shows its overlay above everything
else and has the settings window (`ui/`).

- `main.rs`: start, settings, and what happens on changes
- `backend.rs`: finds, starts and stops the backend. It ends with the app, also after a crash.
- `overlay.rs`: the HUD window. On macOS it is turned into an `NSPanel` after Tauri created it: a plain window would only
  be above other apps in fullscreen if the app had no Dock icon.
- `menu.rs`: tray menu, and the menu bar on macOS
- `settings_window.rs`: the window and the commands it can call

Settings, player list, `backend.log` and an optional `.env` are in `~/Library/Application Support/NFL Fantasy HUD`, on
Windows in `%APPDATA%\NFL Fantasy HUD`.

## Run it

Create `.venv` once with `../run_backend.sh`. Then, with the installed app closed:

```bash
cargo run
```

`PORT=8091 cargo run` uses another port, to run next to the installed app. `../build_mac_app.sh` builds the Mac app.

## Windows

`.github/workflows/windows.yml` builds a folder with everything in it. Download the artifact, unpack it and start
`NFL Fantasy HUD.exe`. It isn't signed, so SmartScreen warns. There is no installer yet, and releases only contain the
Mac app.

To check by hand: the HUD above a fullscreen stream, clicks, fading, sound, screens with different scaling, and whether
opening the app again shows the settings.
