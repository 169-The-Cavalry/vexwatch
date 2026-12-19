"""
The app's "brain": turns raw API answers into exactly what each screen needs.

    events_for(pattern)               -> tournament picker
    event_board(event_id, pattern)    -> match list (front screen)
    team_detail(event_id, team_id)    -> team page

The browser gets small, ready-to-draw JSON. All the API work, caching and
arithmetic happen here, on the server.
"""

import re
from datetime import datetime, timedelta, timezone

from .client import ApiError
from .estimates import estimate_starts

# How long to keep each kind of answer (seconds). Matches change most.
TTL_MATCHES = 30
TTL_RANKINGS = 60
TTL_SKILLS = 120
TTL_AWARDS = 300
TTL_EVENT = 600
TTL_EVENT_LIST = 1800
TTL_TEAMS = 6 * 3600

# API "round" codes (RobotEvents v2). Order = order they're played in.
ROUNDS = {
    1: ("Practice", "P", 0),
    2: ("Qualification", "Q", 1),
    6: ("Round of 16", "R16", 2),
    3: ("Quarterfinal", "QF", 3),
    4: ("Semifinal", "SF", 4),
    5: ("Final", "F", 5),
}


# ---------------------------------------------------------------- small helpers
def parse_time(text):
    """API timestamps look like 2026-12-05T09:30:00-05:00. Returns an aware datetime or None."""
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def iso(dt):
    return dt.isoformat() if dt else None


def minutes(td):
    return round(td.total_seconds() / 60, 1) if td is not None else None


def parse_pattern(text):
    """
    "169*"        -> 169A ... 169Z      (* = exactly one letter)
    "169*, 2915A" -> several patterns, comma-separated
    Returns (regex that matches a team number, list of candidate numbers to ask the API about).
    The API has no wildcard search, so we spell out the 26 possibilities.
    """
    parts = [p.strip().upper() for p in (text or "").split(",") if p.strip()]
    if not parts:
        raise ValueError("Enter a team pattern such as 169*")
    candidates = []
    for p in parts:
        if not re.fullmatch(r"[0-9A-Z*]+", p):
            raise ValueError(f"'{p}' has characters a team number can't have")
        if p.count("*") > 1:
            raise ValueError(f"'{p}': use at most one * per pattern")
        if "*" in p:
            candidates += [p.replace("*", letter) for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
        else:
            candidates.append(p)
    regex = re.compile("^(?:" + "|".join(re.escape(p).replace(r"\*", "[A-Z]") for p in parts) + ")$")
    return regex, candidates


def round_info(match):
    return ROUNDS.get(match.get("round"), ("Round", "M", 9))


def short_name(match):
    _, prefix, _ = round_info(match)
    if prefix in ("Q", "P"):
        return f"{prefix}{match.get('matchnum')}"
    return f"{prefix} {match.get('instance')}-{match.get('matchnum')}"


def sort_key(match):
    return (round_info(match)[2], match.get("instance") or 0, match.get("matchnum") or 0)


def complete_label(last_round):
    """
    What to say when every match posted so far is over. Later rounds may not be
    posted yet, so name the round that ended unless it was the final.
    """
    if last_round == "Final":
        return "All matches complete"
    return f"{last_round} matches complete"


# A started match still showing 0-0 after this long is taken to be a real 0-0 result.
ZERO_ZERO_AFTER = timedelta(minutes=20)


def is_scored(match, now):
    """
    Is this match over, with its result posted?

    The real API has a "scored" field, but it stays false even for events that
    ended weeks ago (seen December 2026). So we look at the scores themselves:
    they are 0-0 until the result is posted.
    """
    if match.get("scored"):
        return True
    if any(a.get("score") for a in match.get("alliances") or []):
        return True
    started = parse_time(match.get("started"))
    return started is not None and now - started >= ZERO_ZERO_AFTER


class MatchWatcher:
    """
    Remembers when we first saw each match get scored: our fallback for
    "when did it end?" if the API doesn't give real start times.
    Only trustworthy while someone keeps the app open; after a long gap
    (or the very first look at an event) we record "unknown" instead.
    """
    MAX_GAP = timedelta(minutes=3)

    def __init__(self):
        self.first_scored = {}
        self.last_look = {}

    def note(self, event_id, raw_matches, now):
        last = self.last_look.get(event_id)
        trustworthy = last is not None and now - last <= self.MAX_GAP
        for m in raw_matches:
            if is_scored(m, now) and m["id"] not in self.first_scored:
                self.first_scored[m["id"]] = now if trustworthy else None
        self.last_look[event_id] = now


# ---------------------------------------------------------------- the service
class VexService:
    def __init__(self, client, program_id=None, recent_minutes=10, match_minutes=2.5, clock=None):
        self.client = client
        self.program_id = program_id
        self.recent = timedelta(minutes=recent_minutes)
        self.match_length = timedelta(minutes=match_minutes)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.watcher = MatchWatcher()

    # ------------------------------------------------------------ teams & events
    def my_teams(self, pattern):
        regex, candidates = parse_pattern(pattern)
        params = {"number[]": candidates}
        if self.program_id:
            params["program[]"] = [self.program_id]
        teams = self.client.get_all("/teams", params, ttl=TTL_TEAMS)
        return [t for t in teams if regex.match(t.get("number", ""))]

    def events_for(self, pattern):
        teams = self.my_teams(pattern)
        if not teams:
            return {"teams": [], "events": []}
        events = self.client.get_all("/events", {"team[]": [t["id"] for t in teams]}, ttl=TTL_EVENT_LIST)
        now = self.clock()
        summaries = [self._event_summary(e, now) for e in events]
        recent_cutoff = now - timedelta(days=150)
        summaries = [s for s in summaries
                     if s["status"] != "past" or (parse_time(s["end"]) or now) >= recent_cutoff]
        by_start = lambda s: parse_time(s["start"]) or now  # noqa: E731
        today = sorted((s for s in summaries if s["status"] == "today"), key=by_start)
        upcoming = sorted((s for s in summaries if s["status"] == "upcoming"), key=by_start)
        past = sorted((s for s in summaries if s["status"] == "past"), key=by_start, reverse=True)
        return {"teams": [t["number"] for t in teams], "events": today + upcoming + past[:12]}

    def lookup_sku(self, sku):
        sku = (sku or "").strip().upper()
        if not re.fullmatch(r"RE-[A-Z0-9-]+", sku):
            raise ValueError("Event codes look like RE-V5RC-26-1234")
        events = self.client.get_all("/events", {"sku[]": [sku]}, ttl=TTL_EVENT_LIST)
        if not events:
            raise LookupError(f"No event found with code {sku}")
        return self._event_summary(events[0], self.clock())

    def _event_summary(self, e, now):
        start, end = parse_time(e.get("start")), parse_time(e.get("end"))
        status = "upcoming"
        if start and end:
            local_today = now.astimezone(start.tzinfo).date()
            if start.date() <= local_today <= end.date():
                status = "today"
            elif end.date() < local_today:
                status = "past"
        loc = e.get("location") or {}
        return {
            "id": e["id"], "sku": e.get("sku"), "name": e.get("name"),
            "start": e.get("start"), "end": e.get("end"), "status": status,
            "venue": loc.get("venue"), "city": loc.get("city"), "region": loc.get("region"),
            "divisions": [d.get("name") for d in e.get("divisions") or []],
        }

    # ------------------------------------------------------------ matches
    def _event_matches(self, event_id, regex):
        """All non-practice matches at the event, normalized, with estimates."""
        now = self.clock()
        event = self.client.get_one(f"/events/{event_id}", ttl=TTL_EVENT)
        divisions = event.get("divisions") or [{"id": 1, "name": "Division 1"}]
        all_matches, division_info = [], []

        for div in divisions:
            raw = self.client.get_all(f"/events/{event_id}/divisions/{div['id']}/matches",
                                      ttl=TTL_MATCHES)
            self.watcher.note(event_id, raw, now)
            matches = sorted((self._normalize(m, regex, div, now) for m in raw if m.get("round") != 1),
                             key=lambda m: m["_sort"])
            estimates, lateness, cycle = estimate_starts(matches, now)
            for m in matches:
                m["est_start"] = estimates.get(m["id"])
            division_info.append({
                "name": div.get("name"),
                "late_minutes": minutes(lateness),
                "cycle_minutes": minutes(cycle),
                "underway": any(m["started"] or m["scored"] for m in matches),
                "finished": bool(matches) and all(m["scored"] for m in matches),
                "complete_label": complete_label(matches[-1]["round"]) if matches else None,
            })
            all_matches += matches

        all_matches.sort(key=lambda m: (m["_sort"], m["division"] or ""))
        return event, all_matches, division_info, now

    def _normalize(self, m, regex, division, now):
        scored = is_scored(m, now)
        alliances = {a.get("color"): a for a in m.get("alliances") or []}

        def side(color):
            a = alliances.get(color) or {}
            teams = []
            for entry in a.get("teams") or []:
                ref = entry.get("team") or {}
                number = ref.get("name") or ""
                teams.append({"id": ref.get("id"), "number": number,
                              "mine": bool(regex.match(number)), "sitting": bool(entry.get("sitting"))})
            return {"score": a.get("score") if scored else None, "teams": teams}

        started = parse_time(m.get("started"))
        seen_scored = self.watcher.first_scored.get(m["id"])
        if started:
            finished = started + self.match_length if scored else None
        else:
            finished = seen_scored                    # our own observation, if any
            started = seen_scored - self.match_length if seen_scored else None

        red, blue = side("red"), side("blue")
        return {
            "id": m["id"],
            "name": short_name(m),
            "long_name": m.get("name"),
            "round": round_info(m)[0],
            "division": (division or {}).get("name"),
            "field": m.get("field"),
            "scheduled": parse_time(m.get("scheduled")),
            "started": started,
            "finished": finished,
            "scored": scored,
            "red": red,
            "blue": blue,
            "mine": any(t["mine"] for t in red["teams"] + blue["teams"]),
            "_sort": sort_key(m),
        }

    @staticmethod
    def _state(m):
        if m["scored"]:
            return "final"
        if m["started"]:
            return "on_field"
        return "upcoming"

    @staticmethod
    def _result(m, is_ours):
        """Win/loss from the point of view of the teams `is_ours(team)` picks out."""
        if not m["scored"]:
            return None
        rs, bs = m["red"]["score"] or 0, m["blue"]["score"] or 0
        winner = "red" if rs > bs else "blue" if bs > rs else None
        red_ours = any(is_ours(t) for t in m["red"]["teams"])
        blue_ours = any(is_ours(t) for t in m["blue"]["teams"])
        if red_ours and blue_ours:                     # our teams on both sides
            if winner is None:
                return {"kind": "club", "label": "Tie"}
            nums = [t["number"] for t in m[winner]["teams"] if is_ours(t)]
            return {"kind": "club", "label": f"{' & '.join(nums)} won", "winner": winner}
        ours = "red" if red_ours else "blue" if blue_ours else None
        if ours is None:
            return {"kind": "none", "winner": winner}
        if winner is None:
            return {"kind": "tie", "label": "T"}
        return {"kind": "win" if winner == ours else "loss",
                "label": "W" if winner == ours else "L", "winner": winner}

    def _serialize(self, m, is_ours, cutoff=None):
        return {
            "id": m["id"], "name": m["name"], "long_name": m["long_name"],
            "division": m["division"], "field": m["field"],
            "state": self._state(m),
            "scheduled": iso(m["scheduled"]), "started": iso(m["started"]),
            "finished": iso(m["finished"]), "est_start": iso(m.get("est_start")),
            "red": m["red"], "blue": m["blue"],
            "result": self._result(m, is_ours),
            "recent": cutoff is None or not m["scored"]
                      or (m["finished"] is not None and m["finished"] >= cutoff),
        }

    # ------------------------------------------------------------ screens
    def _my_teams_here(self, event_id, regex, candidates):
        """Our teams at this event, for the row of team links. Empty if the API fails."""
        try:
            here = self.client.get_all(f"/events/{event_id}/teams", {"number[]": candidates},
                                       ttl=TTL_EVENT)
        except ApiError:
            return []
        return sorted(({"id": t["id"], "number": t["number"]} for t in here
                       if regex.match(t.get("number", ""))), key=lambda t: t["number"])

    def event_board(self, event_id, pattern):
        regex, candidates = parse_pattern(pattern)
        event, matches, divisions, now = self._event_matches(event_id, regex)
        cutoff = now - self.recent
        mine = [self._serialize(m, lambda t: t["mine"], cutoff) for m in matches if m["mine"]]

        return {
            "event": self._event_summary(event, now),
            "server_now": iso(now),
            "recent_minutes": minutes(self.recent),
            "divisions": divisions,
            "my_teams": self._my_teams_here(event_id, regex, candidates),
            "matches": mine,
        }

    def team_detail(self, event_id, team_id, pattern):
        regex, candidates = parse_pattern(pattern)
        event, matches, divisions, now = self._event_matches(event_id, regex)
        team = self.client.get_one(f"/teams/{team_id}", ttl=TTL_TEAMS)
        is_this_team = lambda t: t["id"] == team_id  # noqa: E731

        theirs = [m for m in matches
                  if any(t["id"] == team_id for t in m["red"]["teams"] + m["blue"]["teams"])]
        rows = [self._serialize(m, is_this_team) for m in theirs]

        # Numbers we can work out ourselves from qualification matches
        played, points_for, points_against, high = 0, 0, 0, None
        for m in theirs:
            if not m["scored"] or not m["name"].startswith("Q"):
                continue
            ours = "red" if any(is_this_team(t) for t in m["red"]["teams"]) else "blue"
            other = "blue" if ours == "red" else "red"
            played += 1
            points_for += m[ours]["score"] or 0
            points_against += m[other]["score"] or 0
            high = max(high or 0, m[ours]["score"] or 0)

        loc = team.get("location") or {}
        return {
            "server_now": iso(now),
            "event": self._event_summary(event, now),
            "team": {
                "id": team["id"], "number": team.get("number"), "name": team.get("team_name"),
                "robot": team.get("robot_name"), "organization": team.get("organization"),
                "city": loc.get("city"), "region": loc.get("region"), "country": loc.get("country"),
                "grade": team.get("grade"), "mine": bool(regex.match(team.get("number", ""))),
            },
            "my_teams": self._my_teams_here(event_id, regex, candidates),
            "ranking": self._ranking(event, team_id),
            "skills": self._skills(event_id, team_id),
            "awards": self._awards(event_id, team_id),
            "computed": {
                "played": played,
                "avg_for": round(points_for / played, 1) if played else None,
                "avg_against": round(points_against / played, 1) if played else None,
                "high": high,
            },
            "next_match": next((r for r in rows if r["state"] != "final"), None),
            "matches": rows,
        }

    # Each extra below fails quietly: a team page without skills is better than no page.
    def _ranking(self, event, team_id):
        for div in event.get("divisions") or []:
            try:
                rows = self.client.get_all(f"/events/{event['id']}/divisions/{div['id']}/rankings",
                                           ttl=TTL_RANKINGS)
            except ApiError:
                continue
            for r in rows:
                if (r.get("team") or {}).get("id") == team_id:
                    keys = ("rank", "wins", "losses", "ties", "wp", "ap", "sp",
                            "high_score", "average_points", "total_points")
                    out = {k: r.get(k) for k in keys}
                    out["of"] = len(rows)
                    out["division"] = div.get("name")
                    return out
        return None

    def _skills(self, event_id, team_id):
        try:
            rows = self.client.get_all(f"/events/{event_id}/skills", {"team[]": [team_id]},
                                       ttl=TTL_SKILLS)
        except ApiError:
            return None
        rows = [r for r in rows if (r.get("team") or {}).get("id") == team_id]
        if not rows:
            return None
        out = {"rank": rows[0].get("rank")}
        for r in rows:
            if r.get("type") in ("driver", "programming"):
                out[r["type"]] = r.get("score")
        out["combined"] = (out.get("driver") or 0) + (out.get("programming") or 0)
        return out

    def _awards(self, event_id, team_id):
        try:
            rows = self.client.get_all(f"/events/{event_id}/awards", ttl=TTL_AWARDS)
        except ApiError:
            return []
        won = []
        for a in rows:
            for w in a.get("teamWinners") or []:
                if (w.get("team") or {}).get("id") == team_id:
                    won.append(re.sub(r"\s*\(.*\)$", "", a.get("title") or ""))
        return won
