# 🏈 NFL Fantasy Live Game HUD

Your fantasy league as a slim live overlay on top of any NFL stream. An app for macOS and
Windows, for [Sleeper](https://sleeper.com) and [ESPN](https://fantasy.espn.com) leagues, made for game days on a TV or projector.

![The HUD with three matchups and a player card](docs/images/hud.png)

## Installation

**[Website with all install steps](https://sunkarr.github.io/NFL-Fantasy-Live-Game-HUD/)**

**Mac** with Apple Silicon and macOS 11 or newer: get `NFL-Fantasy-HUD.dmg` from the
[releases](https://github.com/Sunkarr/NFL-Fantasy-Live-Game-HUD/releases) and drag the app into *Applications*.
If there is no release yet, build the app yourself (see [Development](#development)).

The Mac app isn't notarized by Apple, so macOS may refuse to open it. If you trust it, run this once:

```bash
xattr -cr "/Applications/NFL Fantasy HUD.app"
```

**Windows** 10 or 11 (64-bit): get `NFL-Fantasy-HUD-Windows-Setup.exe` from the same page and run it. It isn't signed, so
SmartScreen may warn. If you trust it, choose *More info* and *Run anyway*.

**Updates:** the app looks for a new version when the settings open and shows what has changed. *Install and Restart*
does the rest; your settings are kept. *Check for Updates…* in the menu looks again.

## Features

- **Live matchups**: scores, the points split in the managers' colors, and how much playing time is used up.
  Leagues with more than three matchups move step by step or as a ticker.
- **Projected result**: a dot on the points bar shows who is projected to win and how clearly. It moves with the games.
- **Red zone**: a dot for each starter whose team is in the red zone.
- **Cards** for players, big plays and injuries, with optional sounds. The player cards show everyone with points or only
  the top 10 of each position:

![Player, highlight and injury card](docs/images/cards.png)

- **Live table**: when all games of a time slot are over, the standings unfold below the card for up to a minute, as if
  the week ended now, and teams slide to their new rank. Only in the regular season of your league. Turn it off or see a
  *Preview* in the *Display* tab.

<img src="docs/images/live-table.png" width="378" alt="The live table with eight teams, five of them on a new rank">

- **Stays out of the way**: clicks go through to the stream, and the HUD fades while the mouse is over it.
- **Any display**: pick the MacBook, a TV, a projector or an AirPlay screen.

### Reading the HUD

| Element | Meaning |
| :--- | :--- |
| White score | This team leads |
| Colored bar | Share of the points of both teams |
| Dot on the colored bar | Where the bar is projected to split in the end, in the color of the projected winner |
| Thin gray bar | Playing time used by the starters, from both sides towards the middle |
| Colored dots, `3+` | Starters currently in the red zone |
| `#1` | Rank at the position within your league this week |
| `B` | The player is on the bench |
| `QUES`, `DOUB`, `OUT`, `IR` | Injury status |
| `+2` on a photo | Alerts still waiting |
| `▲1`, `▼2`, `–` | Places won or lost in the live table since it was last shown, for the first one of a week since the week before |
| Dashed line in the live table | Playoff places. Not shown if everyone gets in or the league has divisions |

## Getting started

1. Open the app and go to the *League* tab.
2. Choose the platform and enter your league ID, the number in the address of your league page:
   - Sleeper: `sleeper.com/leagues/<League ID>`
   - ESPN: `fantasy.espn.com/football/league?leagueId=<League ID>`
3. Pick the screen and the live table in the *Display* tab, and highlights, injuries and sounds in the *Alerts* tab.
4. Click *Save & Close*. The HUD appears at the top of the chosen screen.

Every setting has an info button that explains it.

| Shortcut | Action |
| :--- | :--- |
| `Cmd+H` | Show or hide the HUD |
| `Cmd+S` | Open the settings, like a click on the Dock icon |
| `Cmd+M` | Highlight sound on or off |
| `Cmd+Q` | Quit |

The shortcuts work while the app is active. Everything is also in its menu bar item. Closing the settings leaves the HUD
running.

### Private ESPN leagues

These need the cookies `espn_s2` and `SWID` of your ESPN login. Pick ESPN in the *League* tab and enter them there.
Treat them like a password: the app stores them unencrypted in its `settings.json`, which only your user can read.

### Browser and OBS

While the app runs, the overlay is also available at `http://localhost:8080/overlay`, for example as an OBS browser
source (1920 × 78, or 1920 × 500 to include the live table). It can only be reached from the same computer. If another app uses port 8080, choose a different one
in the *Advanced* tab, which also shows the address to copy. The scripts in `tampermonkey/` contain the port as well.

## Development

The app is a [Tauri](https://tauri.app) shell in Rust (`desktop/`) that shows a web overlay (`static/`) and bundles a
Python backend (`main.py`, `src/`). The backend polls Sleeper and ESPN and pushes changes to the overlay over a
WebSocket. [`desktop/README.md`](desktop/README.md) explains the shell and the Windows version.

You need the Xcode command line tools, [Rust](https://rustup.rs), and Python 3 to run the backend from the repository.

```bash
# Build the app. Quits a running one and updates /Applications, if it is installed there
./build_mac_app.sh

# Only build it
SKIP_INSTALL=1 ./build_mac_app.sh

# Build the DMG
./create_dmg.sh

# Run the tests
.venv/bin/python -m unittest discover tests
(cd desktop && cargo test)
```

To try changes without building, quit the app and start `./run_backend.sh`. It sets up `.venv`, stops whatever uses
port 8080 and serves the overlay at `http://localhost:8080/overlay`. If you then open the app, it uses this backend.
This backend also has a test board with test alerts and demo leagues at `http://localhost:8080/admin`. The app doesn't
include it.

Manager colors are defined in [`src/config.py`](src/config.py). The app icon is generated from
[`static/app_icon.svg`](static/app_icon.svg) with `scripts/generate_icons.sh`.

### Releases

Add user-visible changes to [`CHANGELOG.md`](CHANGELOG.md) under "Unreleased". They decide the next version, so never
edit `VERSION` by hand.

```bash
# Show the current and the next version
scripts/release.sh

# Update VERSION and CHANGELOG.md, commit and tag. Doesn't push
scripts/release.sh auto
```

Pushing the tag lets GitHub Actions build the app for macOS and Windows and publish the release. Installed apps then
offer it. The signing key is explained in [`desktop/README.md`](desktop/README.md#updates).

## Support

If the HUD makes your Sundays better, you can [buy me a coffee](https://buymeacoffee.com/jonasbratschi).

## Contributing

**You are explicitly invited to work on this project.** Fix a bug, build a feature, add another fantasy platform, or take
the whole thing somewhere new: the same kind of overlay would suit the NBA, NHL, MLB or your favorite soccer league.
Today the backend only knows football, but the app shell, the overlay and the alerts are a good starting point. Extend
it here or build your own version from a fork, the [MIT License](LICENSE) allows both.

[CONTRIBUTING.md](CONTRIBUTING.md) shows how to start. Not sure where? Open an
[issue](https://github.com/Sunkarr/NFL-Fantasy-Live-Game-HUD/issues/new/choose) with your idea. For bugs, *Report a Bug*
in the app's settings opens the right form. Please report security problems privately, as described in
[SECURITY.md](SECURITY.md).

## License

[MIT](LICENSE). This project is not affiliated with the NFL, Sleeper or ESPN. Their names, logos and player photos belong
to their owners and are not covered by the license.
