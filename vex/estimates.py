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

This file has no Flask and no API code, so it is easy to test on its own.
See tests/test_estimates.py.
"""

from datetime import timedelta
from statistics import median

DEFAULT_CYCLE = timedelta(minutes=4)
LOOKBACK = 4                          # how many recent matches to learn from
MAX_SENSIBLE_GAP = timedelta(minutes=20)  # ignore gaps like lunch when measuring cycle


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
    started = [m for m in matches if m.get("started")]
    recent = started[-lookback:]

    lates = [m["started"] - m["scheduled"] for m in recent if m.get("scheduled")]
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

    # Only matches after the last one that has begun (started or scored) are "upcoming".
    last_begun = max((i for i, m in enumerate(matches) if m.get("started") or m.get("scored")),
                     default=-1)
    previous = started[-1]["started"] if started else None

    estimates = {}
    for m in matches[last_begun + 1:]:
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

    return estimates, lateness, cycle


def _scheduled_cycle(matches):
    """Fallback before anything has started: the gap the schedule itself uses."""
    times = [m["scheduled"] for m in matches if m.get("scheduled")]
    gaps = [b - a for a, b in zip(times, times[1:]) if timedelta(0) < b - a < MAX_SENSIBLE_GAP]
    return median(gaps) if gaps else None
