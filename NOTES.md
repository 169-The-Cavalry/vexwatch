# VEX Watch: Notes

_Last updated: 2026-12-18_

## What this is
A Flask web app, run in Docker, that lets you follow your own teams' matches at a
VEX tournament from a phone. It shows a filtered match list, live results and
estimated start times. It's also a classroom project: students extend it and test
their changes on a shared test server.

## Current state
- The app works in demo mode (simulated tournament) and with the real
  events.vex.com API. First used on live data 2026-12-18 (Akron signature event,
  RE-V5RC-26-4247).
- Tests run in the Docker build (`docker build --target test .`).
- GitHub: `169-The-Cavalry/vexwatch` (public). It moved there from
  `THS-Advanced-Computer-Science`; the old address only redirects.
- Home server (debugging only, not a real deployment): live copy on port 8080
  and demo copy on 8081, both deployed from `main` with `deploy/deploy.sh`.
- School server: also set up (details not recorded here).
- No release tags yet.

## Where we left off
- 2026-12-18: Fixed matches sticking on "On field now" after they ended. The
  API's `scored` field never becomes true, so `is_scored()` in `vex/service.py`
  now goes by the scores. Tests are in `tests/test_scored.py`.
- Checked the fix from the laptop against live Akron data: Q4 and Q5 show as
  wins. Not yet confirmed on the deployed copy as a match finishes (Q15 is the
  first chance).
- Changed `ebielF` to `ebielf` in `deploy/ports.txt` to match a lowercase Linux
  username.

## Next steps
1. Watch a match finish on the deployed copy: it should go from "On field now" to
   a win or loss. Also watch for a result showing too early (see Open questions).
2. On the school server, run `git remote -v` in the clone. If it shows the old
   organization, run
   `git remote set-url origin https://github.com/169-The-Cavalry/vexwatch.git`.
3. Finish checking the API assumptions listed in README.md. Seen so far: real
   start times arrive, times include their offset, and round codes 2 to 6 appear
   as expected. Still to check: how far the data lags behind VEX Via.
4. When ready for a real release, on the laptop:
   `git tag v1.0 && git push origin v1.0`, then run `./deploy/deploy.sh` on the
   production server.

## Open questions / decisions
- Does the API ever post partial scores during a match? If so, the app would show
  a win or loss too early. Not yet observed either way.
- A started match still at 0-0 after 20 minutes is treated as a real 0-0 tie
  (`ZERO_ZERO_AFTER` in `vex/service.py`).
- Servers use `deploy/deploy.sh` (port 8080, demo copy on 8081), not plain
  `docker compose`. Compose (port 8000) is for local/quick runs.
- Until there's a tag, deploy with `./deploy/deploy.sh main` and
  `./deploy/deploy.sh --demo main`. Without `main`, the script wants a `v*` tag.
- Home server settings folder: `VEXWATCH_CONF` is set in `~/.bashrc` to
  `~/projects/vexwatch-config`, to avoid having two folders named `vexwatch`.
  The script's default is still `~/vexwatch`.
- Keep gunicorn at ONE worker: the cache and match watcher live in memory.

## Gotchas
- Don't trust the API's `scored` field: it was false for every match checked, even
  at events that ended days earlier (Downingtown, Worcester). Unplayed matches
  show 0-0, not blank. The demo does set `scored`, so demo mode hides this bug.
- `deploy.sh` reads `live.env` (required) and `demo.env` (optional) from the
  settings folder, never `.env`. `.env` is for `docker compose`,
  `python app.py` and `test-deploy.sh`.
- Changes to `live.env` or `demo.env` take effect only after rerunning
  `deploy.sh`.
- Keep the settings folder outside the clone, and don't clone into it. The
  script writes its history there, which git would see as local changes.
- `deploy.sh` refuses to run if the server's clone has local changes. Change
  things on the laptop and push. Never edit on the server.
- Run the live and demo deploys one after the other: they share trial port 18080.
- The venv lives in `~/.venvs/vexwatch` (outside OneDrive), not `.venv/`.
