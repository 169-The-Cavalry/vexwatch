"""
Estimating when upcoming matches will really start.

Tournaments almost always run behind the printed schedule, and the gap
tends to grow during the day. We estimate from two things we can see:

  1. How late recent matches started:
         lateness = actual start - scheduled start
     (median of the last few, so one odd match doesn't throw it off)

  2. How fast matches are actually cycling:
         cycle = time between one match starting and the next
     (median of recent gaps)

For each match that hasn't started, in run order:

      estimate = the LATER of
                   scheduled time + current lateness
                   previous match's estimate + cycle
      and never earlier than "now" (a match that hasn't started
      can't start in the past).

The first rule handles a steady delay. The second handles a backlog,
and the "never before now" rule handles a stall (a field fault, a long
timeout): every estimate slides forward until matches resume.

Lateness and cycle start fresh each day of a multi-day tournament:
yesterday afternoon's delay says nothing about this morning.

This file has no Flask and no API code, so it is easy to test on its own.
See tests/test_estimates.py.
"""

from datetime import timedelta
from statistics import median

DEFAULT_CYCLE = timedelta(minutes=4)
LOOKBACK = 4                          # how many recent matches to learn from
MAX_SENSIBLE_GAP = timedelta(minutes=20)  # ignore gaps like lunch when measuring cycle
OVERNIGHT = timedelta(hours=6)          # a longer jump in the schedule means a new day


def estimate_starts(matches, now, lookback=LOOKBACK, default_cycle=DEFAULT_CYCLE):
    """
    matches: dicts already sorted in the order they will be played. Each has
             "id", "scheduled" (datetime or None), "started" (datetime or None),
             and "scored" (True once results are posted, even if we never
             learned the start time).
    Returns (estimates, lateness, cycle):
        estimates: {match id: estimated start datetime} for matches not yet started
        lateness:  timedelta, how far behind schedule things are running
        cycle:     timedelta, measured time per match
    """
    days = _split_days(matches)

    # Only matches after the last one that has begun (started or scored) are "upcoming".
    last_begun = max((i for i, m in enumerate(matches) if m.get("started") or m.get("scored")),
                     default=-1)
    started = [m for m in matches if m.get("started")]
    previous = started[-1]["started"] if started else None

    # What we learn on one day is used only for that day's matches.
    pace = {day: _day_pace([m for m, d in zip(matches, days) if d == day], lookback, default_cycle)
            for day in set(days)}

    estimates = {}
    for m, day in list(zip(matches, days))[last_begun + 1:]:
        lateness, cycle = pace[day]
        options = []
        if m.get("scheduled"):
            options.append(m["scheduled"] + lateness)
        if previous is not None:
            options.append(previous + cycle)
        if not options:
            continue                      # no schedule and nothing to chain from
        guess = max(max(options), now)
        estimates[m["id"]] = guess
        previous = guess

    # Report the pace for the day of the next match (or the last day, if all are done).
    if matches:
        lateness, cycle = pace[days[min(last_begun + 1, len(matches) - 1)]]
    else:
        lateness, cycle = timedelta(0), default_cycle
    return estimates, lateness, cycle


def _split_days(matches):
    """
    The tournament day (0, 1, ...) of each match. A long jump in the schedule
    means a new day. Using the jump, not the calendar date, avoids time zone trouble.
    """
    days, day, last = [], 0, None
    for m in matches:
        if m.get("scheduled"):
            if last is not None and m["scheduled"] - last > OVERNIGHT:
                day += 1
            last = m["scheduled"]
        days.append(day)
    return days


def _day_pace(matches, lookback, default_cycle):
    """(lateness, cycle) learned from one day's matches."""
    started = [m for m in matches if m.get("started")]

    lates = [m["started"] - m["scheduled"] for m in started[-lookback:] if m.get("scheduled")]
    # A match postponed to the next day says nothing about how late things are running.
    lates = [late for late in lates if late < OVERNIGHT]
    lateness = median(lates) if lates else timedelta(0)

    gaps = []
    for a, b in zip(started[-(lookback + 1):], started[-lookback:]):
        gap = b["started"] - a["started"]
        if timedelta(0) < gap < MAX_SENSIBLE_GAP:
            gaps.append(gap)
    if gaps:
        cycle = median(gaps)
    else:
        cycle = _scheduled_cycle(matches) or default_cycle
    return lateness, cycle


def _scheduled_cycle(matches):
    """Fallback before anything has started: the gap the schedule itself uses."""
    times = [m["scheduled"] for m in matches if m.get("scheduled")]
    gaps = [b - a for a, b in zip(times, times[1:]) if timedelta(0) < b - a < MAX_SENSIBLE_GAP]
    return median(gaps) if gaps else None
