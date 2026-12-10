"""
A simulated VEX tournament, shaped exactly like the real API's answers.

DemoClient has the same get_one / get_all methods as VexClient, and it
answers the same paths with JSON shaped like events.vex.com returns
(as far as we know the API; see README). So the whole app, including
the code that reads the API's answers, runs the same way in demo mode.

The "live" demo event runs on a simulated clock: it runs behind schedule
(more so as the day goes on), and new matches start and get scored as
you watch. Two settings in .env control it:

    DEMO_SPEED=1     how fast simulated time runs (5 = five times real time)
    DEMO_START=70    where the event is when the server starts, in minutes
                     after the first scheduled match. Negative = before the
                     event starts (e.g. -10). The full qualification schedule
                     takes about 330 minutes, so 320 = nearly over.
"""

import random
import re
from datetime import datetime, timedelta, timezone

PROGRAM = {"id": 1, "name": "VEX V5 Robotics Competition", "code": "V5RC"}
SEASON = {"id": 999, "name": "VEX V5 Robotics Competition 2026-2027 (demo)", "code": None}
DIVISION = {"id": 1, "name": "Division 1", "order": 1}
MATCH_LENGTH = timedelta(minutes=2, seconds=15)   # play time + scoring before results post

CITIES = [("Philadelphia", "Pennsylvania"), ("Wilmington", "Delaware"), ("Cherry Hill", "New Jersey"),
          ("Lancaster", "Pennsylvania"), ("Trenton", "New Jersey"), ("Allentown", "Pennsylvania")]
WORDS = ["Gear", "Volt", "Torque", "Pulse", "Byte", "Titan", "Comet", "Falcon", "Nova", "Quantum",
         "Rogue", "Static", "Vector", "Apex", "Rover", "Ember", "Orbit", "Cobalt"]
SUFFIX = ["Grinders", "Bots", "Squad", "Robotics", "Lab", "Works", "Crew", "Engineers"]


def _iso(dt):
    return dt.isoformat() if dt else None


def _as_list(params, key):
    value = (params or {}).get(key)
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


class DemoClient:
    def __init__(self, seed=169, speed=1.0, start_minutes=70, real_clock=None):
        self.rng = random.Random(seed)
        self.speed = max(0.1, float(speed))
        real_clock = real_clock or (lambda: datetime.now(timezone.utc))
        boot = real_clock().replace(second=0, microsecond=0)

        # Simulated time: starts at the real time the server started, then
        # runs `speed` times faster. The service and the page use this clock too.
        def clock():
            return boot + (real_clock() - boot) * self.speed
        self.clock = clock

        self.teams = self._make_teams()
        mine = [t for t in self.teams if t["number"].startswith("169")]

        self.events = {}
        self.matches = {}        # event id -> list of match "plans"
        self.rosters = {}        # event id -> list of team ids

        # Past event: two weeks ago, finished
        past_start = (boot - timedelta(days=14)).replace(hour=14, minute=0)
        self._add_event(60000, "RE-V5RC-26-9000", "Demo Fall Scrimmage (simulated)",
                        past_start, past_start + timedelta(hours=8), self.teams[:24],
                        lateness_growth=timedelta(seconds=20))

        # Live event: its first match was scheduled `start_minutes` before the server started
        live_start = boot - timedelta(minutes=float(start_minutes))
        self._add_event(60001, "RE-V5RC-26-9001", "Demo Holiday Classic (simulated, live)",
                        live_start, live_start + timedelta(hours=9), self.teams,
                        initial_late=timedelta(minutes=6), lateness_growth=timedelta(seconds=25))

        # Future event: next month, no matches scheduled yet
        future_start = (boot + timedelta(days=30)).replace(hour=14, minute=0)
        self._add_event(60002, "RE-V5RC-26-9002", "Demo Winter Signature Event (simulated)",
                        future_start, future_start + timedelta(hours=9), self.teams, schedule=False)

        self.awards = {60000: self._make_awards(60000, mine)}

    # ---------------------------------------------------------------- setup
    def _make_teams(self):
        rng, teams, used = self.rng, [], set()
        for i, letter in enumerate("ABCD"):
            used.add(f"169{letter}")
            teams.append(self._team(2000 + i, f"169{letter}", f"Alden Robotics {letter}",
                                    "Demo Boys' School", ("Philadelphia", "Pennsylvania")))
        while len(teams) < 36:
            number = f"{rng.randint(200, 99999)}{rng.choice('ABCDEFGHJKLMNPRSTUVXYZ')}"
            if number in used or number.startswith("169"):
                continue
            used.add(number)
            name = f"{rng.choice(WORDS)} {rng.choice(SUFFIX)}"
            teams.append(self._team(3000 + len(teams), number, name,
                                    f"{name.split()[0]} High School", rng.choice(CITIES)))
        for t in teams:
            t["_strength"] = rng.uniform(0.6, 1.4)
        return teams

    def _team(self, team_id, number, name, org, city):
        return {
            "id": team_id, "number": number, "team_name": name, "robot_name": "",
            "organization": org,
            "location": {"city": city[0], "region": city[1], "country": "United States"},
            "registered": True, "program": PROGRAM, "grade": "High School",
        }

    def _add_event(self, event_id, sku, name, start, end, roster, initial_late=timedelta(minutes=4),
                   lateness_growth=timedelta(seconds=15), schedule=True):
        city, region = CITIES[event_id % len(CITIES)]
        self.events[event_id] = {
            "id": event_id, "sku": sku, "name": name,
            "start": _iso(start), "end": _iso(end),
            "season": SEASON, "program": PROGRAM,
            "location": {"venue": "Demo High School Gym", "city": city, "region": region,
                         "country": "United States"},
            "divisions": [DIVISION], "level": "Other", "ongoing": False,
            "awards_finalized": False, "event_type": "tournament",
        }
        self.rosters[event_id] = [t["id"] for t in roster]
        self.matches[event_id] = self._schedule(event_id, roster, start, initial_late,
                                                lateness_growth) if schedule else []

    def _schedule(self, event_id, roster, start, initial_late, lateness_growth):
        """Qualification schedule: every team plays 8 rounds. Matches every 4 scheduled minutes."""
        rng, plans, n = self.rng, [], 0
        teams = list(roster)
        for _round in range(8):
            rng.shuffle(teams)
            for i in range(0, len(teams) - 3, 4):
                n += 1
                group = teams[i:i + 4]
                scheduled = start + timedelta(minutes=4 * (n - 1))
                # Real life: late from the start, and getting later
                late = initial_late + lateness_growth * (n - 1) + timedelta(seconds=rng.randint(-40, 40))
                if n % 17 == 0:
                    late += timedelta(minutes=rng.randint(3, 8))   # the occasional field fault
                plans.append({
                    "id": event_id * 1000 + n, "matchnum": n,
                    "scheduled": scheduled, "actual_start": scheduled + late,
                    "red": group[:2], "blue": group[2:],
                    "red_score": self._score(group[:2]), "blue_score": self._score(group[2:]),
                    "red_auton": rng.random() < 0.5,
                    "field": "Field 1" if n % 2 else "Field 2",
                })
        # Later matches can't start before earlier ones
        for a, b in zip(plans, plans[1:]):
            b["actual_start"] = max(b["actual_start"], a["actual_start"] + timedelta(minutes=2, seconds=50))
        return plans

    def _score(self, alliance):
        strength = sum(t["_strength"] for t in alliance) / 2
        return max(0, int(self.rng.gauss(70 * strength, 15)))

    def _make_awards(self, event_id, mine):
        def ref(t):
            return {"division": {"id": 1, "name": "Division 1", "code": None},
                    "team": {"id": t["id"], "name": t["number"], "code": None}}
        other = self.teams[10]
        titles = [("Excellence Award (VRC/VEXU/VAIRC)", [other]),
                  ("Tournament Champions (VRC/VEXU/VAIRC)", [mine[0], self.teams[7]]),
                  ("Design Award (VRC/VEXU/VAIRC)", [mine[1]])]
        return [{"id": event_id * 10 + i, "event": {"id": event_id}, "order": i, "title": title,
                 "qualifications": [], "teamWinners": [ref(t) for t in winners], "individualWinners": []}
                for i, (title, winners) in enumerate(titles, start=1)]

    # ------------------------------------------------------------ what's visible now
    def _team_ref(self, team):
        return {"team": {"id": team["id"], "name": team["number"], "code": None}, "sitting": False}

    def _match_json(self, event_id, plan, now):
        started = plan["actual_start"] if plan["actual_start"] <= now else None
        scored = plan["actual_start"] + MATCH_LENGTH <= now
        event = self.events[event_id]
        return {
            "id": plan["id"],
            "event": {"id": event_id, "name": event["name"], "code": event["sku"]},
            "division": {"id": 1, "name": "Division 1", "code": None},
            "round": 2, "instance": 1, "matchnum": plan["matchnum"],
            "scheduled": _iso(plan["scheduled"]), "started": _iso(started),
            "field": plan["field"], "scored": scored,
            "name": f"Qualifier #{plan['matchnum']}",
            "alliances": [
                {"color": "blue", "score": plan["blue_score"] if scored else 0,
                 "teams": [self._team_ref(t) for t in plan["blue"]]},
                {"color": "red", "score": plan["red_score"] if scored else 0,
                 "teams": [self._team_ref(t) for t in plan["red"]]},
            ],
        }

    def _visible_matches(self, event_id):
        now = self.clock()
        return [self._match_json(event_id, p, now) for p in self.matches.get(event_id, [])]

    def _rankings(self, event_id):
        now = self.clock()
        stats = {tid: {"wins": 0, "losses": 0, "ties": 0, "wp": 0, "ap": 0, "sp": 0,
                       "high_score": 0, "total_points": 0, "played": 0}
                 for tid in self.rosters[event_id]}
        for p in self.matches.get(event_id, []):
            if p["actual_start"] + MATCH_LENGTH > now:
                continue
            for color, other in (("red", "blue"), ("blue", "red")):
                ours, theirs = p[f"{color}_score"], p[f"{other}_score"]
                for t in p[color]:
                    s = stats[t["id"]]
                    s["played"] += 1
                    s["total_points"] += ours
                    s["high_score"] = max(s["high_score"], ours)
                    s["sp"] += min(ours, theirs)
                    if ours > theirs:
                        s["wins"] += 1
                        s["wp"] += 2
                    elif ours < theirs:
                        s["losses"] += 1
                    else:
                        s["ties"] += 1
                        s["wp"] += 1
                    if (color == "red") == p["red_auton"]:
                        s["ap"] += 1
        order = sorted(stats.items(), key=lambda kv: (-kv[1]["wp"], -kv[1]["ap"], -kv[1]["sp"]))
        by_id = {t["id"]: t for t in self.teams}
        out = []
        for rank, (tid, s) in enumerate(order, start=1):
            team = by_id[tid]
            out.append({
                "id": event_id * 100 + rank, "event": {"id": event_id},
                "division": {"id": 1, "name": "Division 1", "code": None},
                "rank": rank, "team": {"id": tid, "name": team["number"], "code": None},
                "wins": s["wins"], "losses": s["losses"], "ties": s["ties"],
                "wp": s["wp"], "ap": s["ap"], "sp": s["sp"],
                "high_score": s["high_score"], "total_points": s["total_points"],
                "average_points": round(s["total_points"] / s["played"], 1) if s["played"] else 0,
            })
        return out

    def _skills(self, event_id):
        rng = random.Random(event_id)
        entries, combined = [], []
        for tid in self.rosters[event_id]:
            if rng.random() < 0.3:
                continue                    # not every team runs skills
            driver, prog = rng.randint(10, 90), rng.randint(0, 70)
            combined.append((driver + prog, tid, driver, prog))
        combined.sort(reverse=True)
        by_id = {t["id"]: t for t in self.teams}
        for rank, (_total, tid, driver, prog) in enumerate(combined, start=1):
            for kind, score in (("driver", driver), ("programming", prog)):
                entries.append({"id": len(entries) + 1, "event": {"id": event_id},
                                "team": {"id": tid, "name": by_id[tid]["number"], "code": None},
                                "type": kind, "season": SEASON, "division": None,
                                "rank": rank, "score": score, "attempts": rng.randint(1, 3)})
        return entries

    # ------------------------------------------------------------ the API surface
    def get_one(self, path, params=None, ttl=60):
        m = re.fullmatch(r"/teams/(\d+)", path)
        if m:
            return self._find_team(int(m.group(1)))
        m = re.fullmatch(r"/events/(\d+)", path)
        if m:
            return self._find_event(int(m.group(1)))
        raise LookupError(f"Demo API has no single-object path {path}")

    def get_all(self, path, params=None, ttl=60):
        params = params or {}

        if path == "/teams":
            numbers = {n.upper() for n in _as_list(params, "number[]")}
            return [self._public(t) for t in self.teams if not numbers or t["number"] in numbers]

        if path == "/events":
            team_ids = {int(x) for x in _as_list(params, "team[]")}
            skus = {s.upper() for s in _as_list(params, "sku[]")}
            out = []
            for eid, e in self.events.items():
                if team_ids and not team_ids & set(self.rosters[eid]):
                    continue
                if skus and e["sku"].upper() not in skus:
                    continue
                out.append(e)
            return out

        m = re.fullmatch(r"/events/(\d+)/teams", path)
        if m:
            eid = int(m.group(1))
            numbers = {n.upper() for n in _as_list(params, "number[]")}
            return [self._public(t) for t in self.teams
                    if t["id"] in self.rosters.get(eid, []) and (not numbers or t["number"] in numbers)]

        m = re.fullmatch(r"/events/(\d+)/divisions/(\d+)/matches", path)
        if m:
            matches = self._visible_matches(int(m.group(1)))
            return self._filter_team(matches, params)

        m = re.fullmatch(r"/events/(\d+)/divisions/(\d+)/rankings", path)
        if m:
            rows = self._rankings(int(m.group(1)))
            ids = {int(x) for x in _as_list(params, "team[]")}
            return [r for r in rows if not ids or r["team"]["id"] in ids]

        m = re.fullmatch(r"/events/(\d+)/skills", path)
        if m:
            rows = self._skills(int(m.group(1)))
            ids = {int(x) for x in _as_list(params, "team[]")}
            return [r for r in rows if not ids or r["team"]["id"] in ids]

        m = re.fullmatch(r"/events/(\d+)/awards", path)
        if m:
            return self.awards.get(int(m.group(1)), [])

        m = re.fullmatch(r"/teams/(\d+)/matches", path)
        if m:
            tid = int(m.group(1))
            event_ids = [int(x) for x in _as_list(params, "event[]")] or list(self.events)
            out = []
            for eid in event_ids:
                out += self._filter_team(self._visible_matches(eid), {"team[]": [tid]})
            return out

        raise LookupError(f"Demo API has no list path {path}")

    # ------------------------------------------------------------ helpers
    def _filter_team(self, matches, params):
        ids = {int(x) for x in _as_list(params, "team[]")}
        if not ids:
            return matches
        return [m for m in matches
                if any(t["team"]["id"] in ids for a in m["alliances"] for t in a["teams"])]

    def _find_team(self, team_id):
        for t in self.teams:
            if t["id"] == team_id:
                return self._public(t)
        raise LookupError(f"No team {team_id}")

    def _find_event(self, event_id):
        if event_id in self.events:
            return self.events[event_id]
        raise LookupError(f"No event {event_id}")

    @staticmethod
    def _public(team):
        return {k: v for k, v in team.items() if not k.startswith("_")}
