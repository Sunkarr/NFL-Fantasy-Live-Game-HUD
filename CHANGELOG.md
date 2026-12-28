# Changelog

Notable changes for users of NFL Fantasy HUD. New entries go under "Unreleased", in one of the sections
`Breaking`, `Added`, `Changed`, `Removed` or `Fixed`. They decide the next version number
(see `scripts/release.sh`).

## [Unreleased]

## [0.7.0] - 2026-12-28

### Added
- Live table: when all games of a time slot are over, the standings of your league unfold below the player card for up to a minute, as if the week ended now. Teams that gain or lose places slide to their new rank. Only in the regular season of your league; you can turn it off under Display in the settings, and *Preview* there shows an example.

## [0.6.0] - 2026-12-28

### Added
- The new *Advanced* tab in the settings: choose another port if a different app uses 8080, copy the address of the HUD for OBS, update the player list, open the folder with settings and log, and reset the settings.
- Set in the *Alerts* tab how many points make a big play.
- Private ESPN leagues: enter the cookies `espn_s2` and `SWID` in the *League* tab instead of in a file. A `.env` with them still works.

### Changed
- If another app uses the port, the settings say so.
- The app takes the points for a big play from the settings and ignores `HIGHLIGHT_THRESHOLD` in `.env`.

### Fixed
- *Save & Close* is no longer cut off when the settings show an error.

## [0.5.0] - 2026-12-28

### Added
- A dot on the points bar shows the projected result: its color is the projected winner's, and the further it is from the middle, the clearer the win. It moves with the games and disappears when all starters are done.
- "Show only top 10" under Display in the settings limits the player cards to the 10 best players of each position.

### Fixed
- The playing time bar no longer jumps back when a game goes into overtime.
- After switching the league, the points bars and photo rings use the colors of the new league right away.
- The scores of a matchup are centered on the dot between them, also when one is much longer than the other.

## [0.4.0] - 2026-12-25

### Added
- On a MacBook with a notch, the HUD sits below the notch, with black bars beside it that disappear while the mouse is over the HUD. The notch is detected automatically, so nothing changes on a projector or TV. You can turn it off under Display in the settings.

## [0.3.1] - 2026-12-21

### Fixed
- On the Mac, an update no longer leaves a second app icon in the Dock when the app is kept in the Dock.

## [0.3.0] - 2026-12-21

### Added
- The app remembers a Sleeper and an ESPN league ID at the same time. Switching the platform in the dropdown keeps the other platform's ID, so you don't have to type it again.

### Changed
- If you skip versions, the update shows what's new in every version since yours, not only in the newest.

### Fixed
- ESPN leagues show the live points of every team and player, calculated by ESPN with your league's own scoring rules, instead of 0. Two-week playoff rounds count both weeks.

## [0.2.0] - 2026-12-21

### Changed
- The HUD shows no emojis anymore, in highlight cards, hints and player titles.

### Fixed
- Touchdowns show up as TOUCHDOWN instead of BIG PLAY, also when the detailed stats arrive later than the points.

## [0.1.0] - 2026-12-20

### Added
- Windows version with an installer.
- *Report a Bug* in the settings and the menu opens the form on GitHub, with your version filled in.
- Info buttons explain every setting when you hover over them.
- Credits tab with the version number, the GitHub repository and a way to support the project.
- The app updates itself: new versions show what has changed and are installed with one click.
- All settings except the game week are saved and restored on the next start.

### Changed
- The app has a new foundation that also runs on Windows. Your settings are kept.
- The overlay for browsers and OBS can only be reached from the same computer, no longer from the whole network.
- The menu bar item shows the football instead of "HUD".
- The HUD is easier to read on projectors: larger scores, names, photos and badges, and a thicker points bar.
- The leading score is white instead of blue, the other one is dimmed.
- Player, highlight and injury cards also show the manager, the kind of play or the injured body part.
- The setup window is split into the tabs Credits, League, Display and Alerts, and opens with Credits.
- Redesigned football logo.
- The player list and an optional `.env` are now in `~/Library/Application Support/NFL Fantasy HUD`.

### Removed
- The control center with test alerts, the debug mode and the extra entries in the Dock menu.

### Fixed
- The app works on Macs without Python or a copy of the repository: it now includes its backend.
- Quitting the app also stops its backend.
- Switching the game week back to Live had no effect.
