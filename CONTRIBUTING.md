# Contributing to NFL Fantasy HUD

Thank you for your interest! Bug reports, ideas and pull requests are welcome. Please be kind and respectful to each
other.

- **Bugs and ideas:** open an [issue](https://github.com/Sunkarr/NFL-Fantasy-Live-Game-HUD/issues/new/choose).
- **Larger changes:** open an issue first, so that we can agree on the approach before you put work into it.
- **Security problems:** don't open an issue, see [SECURITY.md](SECURITY.md).

## Other sports

Support for other sports such as the NBA is very welcome, here or in your own fork. These parts know about football:

- `src/espn_client.py`, `src/sleeper_client.py` and `src/nfl_game_tracker.py`: leagues, scores and live games
- `src/state_engine.py` and `src/models.py`: playing time, red zone, big plays and injuries
- `static/`: how all of that is shown

The app shell in `desktop/` only starts the backend and shows its page. For support in this repository, please open an
issue first, so that we can agree on how several sports fit together.

## Set up

Fork the repository, clone your fork and create a branch. How to build the app, run the backend alone and use the test
board with demo leagues is in the [README](README.md#development), and how the shell works in
[`desktop/README.md`](desktop/README.md).

You don't need a league of your own: `http://localhost:8080/admin` has demo leagues and test alerts while
`./run_backend.sh` runs.

## Guidelines

- **Out of the way first:** the HUD sits on top of a game. It should stay slim, quiet and readable from the couch.
- **Private by design:** no tracking, no telemetry and no accounts.
- **Few dependencies:** they are all bundled into the app.
- **Both platforms:** leagues of Sleeper and ESPN should keep working, and changes to `desktop/` shouldn't break the
  Windows build.
- **Changelog:** add user-visible changes to [`CHANGELOG.md`](CHANGELOG.md) under "Unreleased". Leave `VERSION` alone,
  releases set it.
- **No personal data:** never commit a `.env`, ESPN cookies or the names of people from your league.
- **Only your own work:** images, sounds and code from others need a license that allows their use here.

## Before you open a pull request

```bash
.venv/bin/python -m unittest discover tests
(cd desktop && cargo test)
```

Try the change in the app or at `http://localhost:8080/overlay`, and add a screenshot if it changes how something looks.
Then open the pull request against `main`. The tests also run on GitHub.

By contributing you agree that your work is published under the [MIT License](LICENSE).
