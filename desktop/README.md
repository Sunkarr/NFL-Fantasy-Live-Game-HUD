# Tauri prototype

Tests whether one app can replace the Swift shell and also run on Windows. It shows the same overlay (`../static`)
and starts the same Python backend.

It can: stay above fullscreen apps, let clicks through, fade under the mouse, switch screens, hide, open the control
center, and stop the backend with the app. Everything is in the tray or menu bar icon.

It can't yet: settings (use the control center), saved settings, sound preview, updates, installer, signing.
On macOS it has no Dock icon, because a plain window only floats above fullscreen apps of others that way. The Swift
app avoids this with an `NSPanel`.

The control center opens at the start and when the app is opened again, because tools like Hidden Bar can hide the menu
bar icon. On macOS, `Cmd+Q` quits the app while that window is active.

## Run it

You need [Rust](https://rustup.rs) and the `.venv` that `../run_backend.sh` creates.

```bash
cargo run
```

A backend that already runs on port 8080, for example the one of the Mac app, is used as it is. To run next to it:

```bash
PORT=8091 cargo run
```

`./build_mac_app.sh` builds `NFL Fantasy HUD Prototype.app` in the repository, with everything in it.

`HUD_SCREEN=1` starts on the second screen. Data and `backend.log` are in the app data folder under
`com.nflfantasy.livehud.prototype`, separate from the Mac app.

## Windows

`.github/workflows/tauri-prototype.yml` builds a folder with everything in it when this branch is pushed. Download the
artifact, unpack it and start `nfl-fantasy-hud.exe`. It isn't signed, so SmartScreen warns.
To check by hand: the HUD above a fullscreen stream, clicks, fading, sound, and screens with different scaling.
