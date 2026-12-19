# VEX Watch

Follow your own teams' matches at a VEX tournament from a phone or tablet:
a match list showing only matches with your teams, live results, and a
running estimate of when each upcoming match will really start.

```
Phone / tablet  --->  this Flask app (Docker)  --->  events.vex.com API
 (the web page)        holds the API key,            (formerly RobotEvents)
                       caches, does the math
```

## Screens

| Screen | What it shows |
|---|---|
| **Choose tournament** | Tournaments your teams are registered for: *Happening today* first, then upcoming, then earlier this season. Or type any event code (RE-…). |
| **Matches** (front screen) | Only matches with one of your teams, in match order. Finished matches stay for 10 minutes, then hide under "Show earlier matches". Results show **W / L / T**, or a purple badge when two of your teams played each other. Upcoming matches show a countdown ("~12 min"), the estimated start and the scheduled time. Tap any team to open its page. |
| **Team** | Rank, record, WP/AP/SP, average and high score, skills, awards, the next match (partner and opponents), and every match at this event. Links to your other teams run across the top. **‹ Matches** goes back to the (refreshed) list. |
| **Settings** ⚙︎ | Your team pattern, saved on this device. |

Opening the app goes straight to the match list if the tournament you last
picked is happening today; otherwise it opens the tournament picker.

## How the start-time estimate works

See `vex/estimates.py` for the full explanation. In short, for each match that
hasn't started yet:

    estimate = later of ( scheduled time + how late recent matches started,
                          previous match's estimate + recent time per match )
               and never earlier than now

At a multi-day tournament, the delay and time per match are learned fresh each day.

## Run it

**Without Docker** (quickest while developing):

The virtual environment lives in `~/.venvs/vexwatch`, outside the project
folder, so cloud-synced folders (OneDrive and the like) don't have to sync it.
Create it once per computer:

*Windows (PowerShell):*

```powershell
py -3.12 -m venv $HOME\.venvs\vexwatch
& $HOME\.venvs\vexwatch\Scripts\Activate.ps1
```

*Linux / macOS:*

```bash
python3 -m venv ~/.venvs/vexwatch   # Debian/Ubuntu/Mint: sudo apt install python3-venv first
source ~/.venvs/vexwatch/bin/activate
```

Then, from the project folder:

```bash
pip install -r requirements-dev.txt
python app.py                      # demo mode; open http://localhost:8000
python -m pytest                   # run the tests
```

In a new terminal, run just the activate line again. In VS Code, choose the
venv once with **Python: Select Interpreter** (Ctrl+Shift+P) and VS Code
remembers it and activates it in its terminals for you.

Settings come from `.env` (copy `.env.example` to `.env`, as below) both for
`python app.py` and for Docker. Without a `.env`, the app runs the demo with
default settings. Flask's debugger is off unless `.env` has `FLASK_DEBUG=1`:
turn it on only on a network you trust, because anyone who can open the page
could use it to run code on your computer.

**With Docker:**

```bash
cp .env.example .env               # then edit .env  (Windows: Copy-Item .env.example .env)
docker compose up --build
```

From a phone on the same Wi-Fi, open `http://<computer's IP>:8000`.
Then use **Add to Home Screen** for full-screen kiosk mode.

## Testing on the classroom test server

Each student runs his own copy, on his own port (listed in `deploy/ports.txt`),
always in demo mode.

```bash
git clone <repo URL> vexwatch      # first time only
cd vexwatch
git switch <your branch>
./deploy/test-deploy.sh            # pull, run tests, build, restart your copy
```

The script prints the address to open in Chrome. Other commands:
`./deploy/test-deploy.sh status`, `logs`, `stop`, and `--no-pull` (build
the code as it is, without pulling first). The tests run inside the Docker
build, so a failing test stops the deploy before anything is replaced.

## Production server (Mr. Alden)

```bash
git tag v1.3 && git push origin v1.3     # on the laptop: release a version
./deploy/deploy.sh                       # on the server: deploy the newest tag
./deploy/deploy.sh rollback              # undo
./deploy/deploy.sh --demo v1.3           # the always-on demo copy (port 8081)
```

Real settings live in `~/vexwatch/live.env`, outside the repo. Each deploy
runs the tests, starts a trial copy on a spare port, and replaces the live
copy only if the trial answers. See the top of `deploy/deploy.sh`.

## Demo mode

With `DEMO_MODE=true` the app runs on a simulated tournament (`vex/demo.py`)
that answers in the same shape as the real API, on the real clock: it began
about 70 minutes before the server started, runs behind schedule, and new
results appear as you watch. Teams 169A–169D are "yours". There's also a
finished event two weeks ago and an upcoming one next month.

Two `.env` settings control the simulation:

| Setting | Meaning | Examples |
|---|---|---|
| `DEMO_SPEED` | How fast simulated time runs | `1` real time, `5` a match every ~50 s |
| `DEMO_START` | Minutes into the event when the server starts | `-10` before it begins, `70` early, `200` mid-day, `320` nearly over |

## Switching to real data: things to check

The demo copies the RobotEvents v2 API as we know it. When real data is
available, check these (all handled in `vex/service.py`):

1. **`started`**: Do match records get a real start time during the event?
   If not, the app falls back to noting when it first saw each result appear
   (only reliable while someone has the app open).
2. **`round` codes**: The app assumes 1 = practice (hidden), 2 = qualification,
   6 = round of 16, 3 = QF, 4 = SF, 5 = final.
3. **Time zones**: Times should include their offset (…-05:00).
4. **`program[]` filter**: The app assumes 1 = V5RC.
5. **How fresh the data is**: Compare against VEX Via during a real event.

## Files

| File | What it does |
|---|---|
| `app.py` | Flask routes and settings |
| `vex/client.py` | Calls the VEX API, with caching and "stale beats nothing" |
| `vex/demo.py` | The simulated tournament |
| `vex/estimates.py` | Start-time estimates (no Flask, easy to test) |
| `vex/service.py` | Turns API data into what each screen needs |
| `static/app.js` | The page: four screens, auto-refresh, countdowns |
| `static/style.css` | Light/dark themes; layout for phone, phone sideways and tablet |
| `tests/` | Unit tests (`python -m pytest`) |
| `requirements.txt` | Packages the app needs (all that goes in the Docker image) |
| `requirements-dev.txt` | Those plus pytest and python-dotenv, for working on the app |

## Ideas for student extensions

- Alert (vibrate/flash) when one of your matches is 10 minutes out
- Show each opponent's rank next to their number on the match list
- Season view: each team's results at every event this season (`/teams/{id}/rankings`)
- Elimination bracket view
- Track how good the estimates were: log estimate vs. actual start, then tune `LOOKBACK`
