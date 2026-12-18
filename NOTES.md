# VEX Watch: Notes

_Last updated: 2026-12-18_

## What this is
A Flask web app, run in Docker, that lets you follow your own teams' matches at a
VEX tournament from a phone. It shows a filtered match list, live results and
estimated start times. It's also a classroom project: students extend it and test
their changes on a shared test server.

## Current state
- The app works in demo mode (simulated tournament) and is written for the real
  events.vex.com API. It hasn't been checked against real event data yet: see
  "Switching to real data" in README.md.
- Tests run in the Docker build (`docker build --target test .`).
- GitHub: `169-The-Cavalry/vexwatch` (public). It moved there from
  `THS-Advanced-Computer-Science`; the old address only redirects.
- Home server (debugging only, not a real deployment): live copy on port 8080
  and demo copy on 8081, both deployed from `main` with `deploy/deploy.sh`.
- School server: also set up (details not recorded here).
- No release tags yet.

## Where we left off
- 2026-12-18: Pointed the laptop's `origin` at the new GitHub organization.
- Got the live and demo copies running on the home server. The clone is in
  `~/projects/vexwatch` and its settings are in `~/projects/vexwatch-config`.
- Only `NOTES.md` changed in the repo.

## Next steps
1. Open the live copy on the home server and confirm it lists real tournaments
   (this proves the API token works).
2. On the school server, run `git remote -v` in the clone. If it shows the old
   organization, run
   `git remote set-url origin https://github.com/169-The-Cavalry/vexwatch.git`.
3. During a real event, check the five API assumptions listed in README.md.
4. When ready for a real release, on the laptop:
   `git tag v1.0 && git push origin v1.0`, then run `./deploy/deploy.sh` on the
   production server.

## Open questions / decisions
- Servers use `deploy/deploy.sh` (port 8080, demo copy on 8081), not plain
  `docker compose`. Compose (port 8000) is for local/quick runs.
- Until there's a tag, deploy with `./deploy/deploy.sh main` and
  `./deploy/deploy.sh --demo main`. Without `main`, the script wants a `v*` tag.
- Home server settings folder: `VEXWATCH_CONF` is set in `~/.bashrc` to
  `~/projects/vexwatch-config`, to avoid having two folders named `vexwatch`.
  The script's default is still `~/vexwatch`.
- Keep gunicorn at ONE worker: the cache and match watcher live in memory.

## Gotchas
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
