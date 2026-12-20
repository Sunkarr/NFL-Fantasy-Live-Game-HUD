# Security Policy

## Supported versions

Only the latest release and the current `main` branch receive security updates.

## Reporting a vulnerability

Please **don't** report security problems in a public issue. Use GitHub's private reporting instead:
[Report a vulnerability](https://github.com/Sunkarr/NFL-Fantasy-Live-Game-HUD/security/advisories/new).

Helpful details are:

- what the problem is and what somebody could do with it
- the steps to reproduce it
- the version of the app (*Credits* tab) and of macOS or Windows

Never include your own ESPN cookies (`espn_s2`, `SWID`). This is a project by one person in their spare time, so an
answer can take a few days. Please give it some time for a fix before you publish anything.

## Good to know

- **ESPN cookies** are only needed for private leagues. They are stored unencrypted in the `.env` in the data folder of
  the app and only sent to ESPN. Treat them like a password.
- **The local server** of the app only listens on your own computer (`127.0.0.1:8080`) and has no login. Started from
  the repository with `./run_backend.sh`, it listens on the whole network unless `HOST=127.0.0.1` is set in `.env`.
- **The app isn't notarized** by Apple. Only download it from the
  [releases](https://github.com/Sunkarr/NFL-Fantasy-Live-Game-HUD/releases) of this repository.
- **Connections:** the app talks to Sleeper, ESPN, Google Fonts and GitHub. There is no tracking.
