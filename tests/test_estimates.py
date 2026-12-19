"""Run with:  python -m pytest   (from the project folder)"""

from datetime import datetime, timedelta, timezone

from vex.estimates import estimate_starts
from vex.service import parse_pattern

T0 = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)


def mins(n):
    return timedelta(minutes=n)


def schedule(n, gap=4):
    """n matches scheduled every `gap` minutes from 9:00, none started."""
    return [{"id": i, "scheduled": T0 + mins(gap * i), "started": None, "scored": False}
            for i in range(n)]


def test_nothing_started_uses_schedule():
    est, late, _ = estimate_starts(schedule(3), now=T0 - mins(30))
    assert late == timedelta(0)
    assert est[0] == T0 and est[2] == T0 + mins(8)


def test_steady_delay_carries_forward():
    matches = schedule(6)
    for m in matches[:3]:                       # first three each started 10 min late
        m["started"] = m["scheduled"] + mins(10)
        m["scored"] = True
    now = matches[2]["started"] + mins(1)
    est, late, cycle = estimate_starts(matches, now)
    assert late == mins(10)
    assert cycle == mins(4)
    assert est[3] == matches[3]["scheduled"] + mins(10)


def test_stall_pushes_estimates_past_now():
    matches = schedule(4)
    matches[0]["started"] = T0
    matches[0]["scored"] = True
    now = T0 + mins(25)                         # nothing has happened for 25 minutes
    est, _, cycle = estimate_starts(matches, now)
    assert est[1] == now                        # "due now", never in the past
    assert est[2] == now + cycle


def test_scored_without_start_time_counts_as_done():
    matches = schedule(3)
    matches[0]["scored"] = True                 # API gave a score but no start time
    est, _, _ = estimate_starts(matches, now=T0 + mins(1))
    assert 0 not in est and 1 in est


def two_days():
    """Four matches on day 1, all started 14 min late, then four from 9:00 on day 2."""
    day1, day2 = schedule(4), schedule(4)
    for m in day1:
        m["started"] = m["scheduled"] + mins(14)
        m["scored"] = True
    for m in day2:
        m["id"] += 4
        m["scheduled"] += timedelta(days=1)
    return day1 + day2


def test_new_day_forgets_yesterdays_delay():
    matches = two_days()
    est, late, _ = estimate_starts(matches, now=T0 + timedelta(days=1) - mins(30))
    assert late == timedelta(0)
    assert all(est[m["id"]] == m["scheduled"] for m in matches[4:])


def test_new_day_learns_its_own_delay():
    matches = two_days()
    matches[4]["started"] = matches[4]["scheduled"] + mins(3)
    est, late, _ = estimate_starts(matches, now=matches[4]["started"] + mins(1))
    assert late == mins(3)
    assert est[5] == matches[5]["scheduled"] + mins(3)


def test_todays_delay_does_not_spill_into_tomorrow():
    matches = two_days()
    matches[3]["started"], matches[3]["scored"] = None, False      # day 1 not finished yet
    est, late, _ = estimate_starts(matches, now=matches[2]["started"] + mins(1))
    assert late == mins(14)
    assert est[3] == matches[3]["scheduled"] + mins(14)
    assert est[4] == matches[4]["scheduled"]


def test_pattern_wildcard_is_one_letter():
    regex, candidates = parse_pattern("169*")
    assert regex.match("169A") and regex.match("169Z")
    assert not regex.match("1690A") and not regex.match("169")
    assert len(candidates) == 26


def test_pattern_list():
    regex, candidates = parse_pattern("169*, 2915a")
    assert regex.match("2915A") and "2915A" in candidates
