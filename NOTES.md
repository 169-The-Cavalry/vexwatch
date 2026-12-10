# VEX Watch: Notes

_Last updated: 2026-12-10_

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
- Deploy scripts exist: `deploy/test-deploy.sh` (students, test server, demo mode
  only) and `deploy/deploy.sh` (production, tagged releases, trial-then-swap,
  rollback).
- **Not a git repo yet**, so there's nothing on GitHub or on any server.

## Where we left off
- 2026-12-10: Worked out the steps for getting the app onto the Linux server.
  Created this file and `.claude/commands/handoff.md`.

## Next steps
1. `git init` and connect to GitHub, then push. (`.gitattributes` and
   `.gitignore` are already in place. Check that `.env` isn't staged.)
2. Make the deploy scripts executable in git:
   `git update-index --chmod=+x deploy/*.sh`
3. Server: clone into `~/apps/vexwatch`, create `~/vexwatch/live.env`
   (chmod 600), tag `v1.0` on the laptop, then run `bash deploy/deploy.sh`.
4. Put real student usernames and ports in `deploy/ports.txt`.
5. During a real event, check the five API assumptions listed in README.md.

## Open questions / decisions
- Production uses `deploy/deploy.sh` (port 8080, demo copy on 8081), not plain
  `docker compose`. Compose (port 8000) is for local/quick runs.
- Keep gunicorn at ONE worker: the cache and match watcher live in memory.

## Gotchas
- On the server, don't clone into `~/vexwatch`. That folder is `deploy.sh`'s
  config/state folder (live.env, deploy history).
- `deploy.sh` refuses to run if the server's clone has local changes. Change
  things on the laptop and push. Never edit on the server.
- The venv lives in `~/.venvs/vexwatch` (outside OneDrive), not `.venv/`.
