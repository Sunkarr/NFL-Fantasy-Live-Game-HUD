# Tauri prototype

Tests whether one app can replace the Swift shell and also run on Windows. It shows the same overlay (`../static`)
and starts the same Python backend.

It can: stay above fullscreen apps, let clicks through, fade under the mouse, switch screens, hide, open the control
center, and stop the backend with the app. Everything is in the tray or menu bar icon.

It can't yet: settings (use the control center), saved settings, sound preview, updates, installer, signing.

The HUD stays when the control center is closed. A click on the Dock icon opens the control center again, a right-click
quits the app. On macOS, the HUD window is turned into an `NSPanel` after Tauri created it: a plain window would only
be above other apps in fullscreen if the app had no Dock icon.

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
