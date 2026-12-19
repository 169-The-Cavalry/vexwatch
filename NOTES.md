# VEX Watch: Notes

_Last updated: 2026-12-19_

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
2026-12-19, during the Akron event. The last two bullets were not yet committed
or deployed when this was written; the rest is live.
- Start-time estimates reset each day (`vex/estimates.py`). A jump of more than 6
  hours in the schedule means a new day.
- When all posted matches are over, the top line names the last round, e.g.
  "Qualification matches complete" (`vex/service.py`). With several divisions,
  each line starts with the division's name.
- "Show earlier matches" jumps to the last completed match, and "Hide" sits just
  above the recent matches (`static/app.js`).
- "Due now" became "Due now/On field" (`static/app.js`, `static/style.css`).
- Team pages list our teams across the top for switching, and a refresh no longer
  scrolls them to the top (`static/app.js`, `static/style.css`,
  `vex/service.py`, new `tests/test_team_page.py`).

## Next steps
1. Commit (include the new `tests/test_team_page.py`), push, run
   `./deploy/deploy.sh main`, then check on the iPhone: team switching,
   "‹ Matches", and the "Due now/On field" row. Not yet tried in Safari.
2. On the school server, run `git remote -v` in the clone. If it shows the old
   organization, run
   `git remote set-url origin https://github.com/169-The-Cavalry/vexwatch.git`.
3. When ready for a real release, on the laptop:
   `git tag v1.0 && git push origin v1.0`, then run `./deploy/deploy.sh` on the
   production server.
4. Later: serve the app over HTTPS, first on the classroom or home server. Decide
   on a hostname and how to get a certificate.
5. After HTTPS: lock screen notifications ("169R plays in about 10 minutes",
   results). iPhones need iOS 16.4+, the app on the home screen, and a tap to
   allow them. The server must also check matches when nobody has the app open,
   and store who wants which alerts. Possible student project.

## Open questions / decisions
- Google Cloud Run is a possible later home. It provides HTTPS itself, but it can
  stop idle copies or run several, which conflicts with the in-memory cache and
  match watcher (see the one-worker rule below).
- If 10+ minutes pass after a round and the next isn't posted, the app shows the
  full list from the first match. Decided to keep this.
- No middle/high school filter: big events split into divisions by size, not
  grade, and all registered 169 teams are high school.
- No automatic page reload after a deploy: not worth it once debugging is done.
- Does the API ever post partial scores during a match? If so, the app would show
  a win or loss too early. Q15 switched correctly, but this wasn't specifically
  checked.
- "Earlier" matches are those that ended more than `RECENT_MINUTES` (10) ago. The
  link shows all of them, with no limit.
- Keep the refresh button: opened from a home screen icon, the app has no browser
  reload button.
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
- The API runs behind: the event uploads all matches in batches, seen 2.5 to 5+
  minutes apart during eliminations (2026-12-19). A match can start and finish
  between batches, so it may never show "On field now". Faster refresh won't help.
- Elimination matches have no scheduled time in the API.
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
- After a deploy that changes `static/` or `templates/`, people must reload the
  page in the browser, or swipe the home screen app away and reopen it. The app's own refresh button only fetches match data.
  Server-only changes reach phones at the next 30-second refresh.
- Run the live and demo deploys one after the other: they share trial port 18080.
- The venv lives in `~/.venvs/vexwatch` (outside OneDrive), not `.venv/`.
