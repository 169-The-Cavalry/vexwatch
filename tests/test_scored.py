"""Deciding when a match is over. The real API leaves "scored" false, even afterward."""

from datetime import datetime, timedelta, timezone

import pytest

from vex.service import VexService, is_scored, parse_pattern

START = datetime(2026, 12, 18, 16, 0, tzinfo=timezone.utc)


def match(red=0, blue=0, started=True, scored=False):
    def side(color, score, number):
        return {"color": color, "score": score,
                "teams": [{"team": {"id": 1, "name": number}, "sitting": False}]}
    return {"id": 1, "round": 2, "instance": 1, "matchnum": 4, "scored": scored,
            "scheduled": START.isoformat(), "started": START.isoformat() if started else None,
            "alliances": [side("red", red, "169A"), side("blue", blue, "2915A")]}


@pytest.mark.parametrize("red, blue, state, kind", [
    (0, 0, "on_field", None),
    (180, 18, "final", "win"),
    (18, 180, "final", "loss"),
    (0, 40, "final", "loss"),
    (42, 42, "final", "tie"),
])
def test_state_comes_from_scores_not_the_flag(red, blue, state, kind):
    now = START + timedelta(minutes=5)
    service = VexService(client=None)
    regex, _ = parse_pattern("169*")
    m = service._normalize(match(red, blue), regex, {"name": "Division 1"}, now)
    assert service._state(m) == state
    result = service._result(m, lambda t: t["mine"])
    assert (result and result["kind"]) == kind


def test_not_started_is_not_scored():
    assert not is_scored(match(started=False), START + timedelta(hours=3))


def test_scored_flag_still_counts():
    assert is_scored(match(scored=True), START)


def test_zero_zero_is_eventually_final():
    assert not is_scored(match(), START + timedelta(minutes=19))
    assert is_scored(match(), START + timedelta(minutes=20))
