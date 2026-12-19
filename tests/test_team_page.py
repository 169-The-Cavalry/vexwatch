"""The team page, using the simulated tournament."""

from vex.demo import DemoClient
from vex.service import VexService


def demo_event():
    client = DemoClient(speed=1, start_minutes=70)
    service = VexService(client, clock=client.clock)
    events = service.events_for("169*")["events"]
    return service, next(e["id"] for e in events if e["status"] == "today")


def test_team_page_lists_the_same_teams_as_the_match_list():
    service, event_id = demo_event()
    board = service.event_board(event_id, "169*")
    ours = board["my_teams"]
    assert len(ours) > 1
    match = board["matches"][0]
    opponent = next(t for t in match["red"]["teams"] + match["blue"]["teams"] if not t["mine"])
    for team_id in (ours[0]["id"], opponent["id"]):
        assert service.team_detail(event_id, team_id, "169*")["my_teams"] == ours
