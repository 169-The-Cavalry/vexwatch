"""
VEX Watch (vwxwatch)- follow your own teams' matches at a VEX tournament.

Flask serves one web page (a small single-page app) plus a JSON API that
the page calls. The browser never talks to the VEX API directly; this
server does, with the secret token, and caches the answers.

    GET /                                    the app
    GET /api/config                          defaults the page needs
    GET /api/events?pattern=169*             tournaments your teams are in
    GET /api/events/lookup?sku=RE-...        find any tournament by its code
    GET /api/event/<id>?pattern=169*         match list for your teams
    GET /api/event/<id>/team/<team_id>       one team's page
"""

import os
from pathlib import Path

# When run locally, read settings from .env next to this file (if there is one).
# python-dotenv is a development tool (requirements-dev.txt), so it's optional:
# in Docker it isn't installed and settings come from the container's environment.
# Variables already set in the environment always win over .env.
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).with_name(".env"))
except ImportError:
    pass

from flask import Flask, jsonify, render_template, request

from vex.client import ApiError, VexClient
from vex.demo import DemoClient
from vex.service import VexService

app = Flask(__name__)

# ---- Settings from environment variables (see .env.example) ----------------
DEMO_MODE = os.environ.get("DEMO_MODE", "true").lower() == "true"
TEAM_PATTERN = os.environ.get("TEAM_PATTERN", "169*")
REFRESH_SECONDS = int(os.environ.get("REFRESH_SECONDS", "30"))
RECENT_MINUTES = float(os.environ.get("RECENT_MINUTES", "10"))
PROGRAM_ID = os.environ.get("VEX_PROGRAM_ID", "1") or None

DEMO_SPEED = float(os.environ.get("DEMO_SPEED", "1") or 1)
DEMO_START = float(os.environ.get("DEMO_START", "70") or 70)

if DEMO_MODE:
    client = DemoClient(speed=DEMO_SPEED, start_minutes=DEMO_START)
    clock = client.clock            # everyone uses the simulated clock
else:
    client = VexClient(os.environ.get("VEX_API_BASE", "https://events.vex.com/api/v2"),
                       os.environ.get("VEX_API_TOKEN", ""))
    clock = None                    # real time

service = VexService(client, program_id=PROGRAM_ID, recent_minutes=RECENT_MINUTES, clock=clock)


def pattern_arg():
    return request.args.get("pattern") or TEAM_PATTERN


# ---- Errors come back as JSON so the page can show a friendly message -------
@app.errorhandler(ValueError)
def bad_input(exc):
    return jsonify({"error": str(exc)}), 400


@app.errorhandler(LookupError)
def not_found(exc):
    return jsonify({"error": str(exc)}), 404


@app.errorhandler(ApiError)
def api_trouble(exc):
    return jsonify({"error": str(exc)}), 502


# ---- Routes ------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html", demo=DEMO_MODE)


@app.route("/api/config")
def config():
    return jsonify({"default_pattern": TEAM_PATTERN, "refresh_seconds": REFRESH_SECONDS,
                    "recent_minutes": RECENT_MINUTES, "demo": DEMO_MODE,
                    "speed": DEMO_SPEED if DEMO_MODE else 1})


@app.route("/api/events")
def events():
    return jsonify(service.events_for(pattern_arg()))


@app.route("/api/events/lookup")
def lookup_event():
    return jsonify(service.lookup_sku(request.args.get("sku", "")))


@app.route("/api/event/<int:event_id>")
def event_board(event_id):
    return jsonify(service.event_board(event_id, pattern_arg()))


@app.route("/api/event/<int:event_id>/team/<int:team_id>")
def team_detail(event_id, team_id):
    return jsonify(service.team_detail(event_id, team_id, pattern_arg()))


@app.route("/healthz")
def healthz():
    return "ok"


if __name__ == "__main__":
    # Development only. In Docker, gunicorn runs the app (see Dockerfile).
    #
    # host 0.0.0.0 lets phones on the same Wi-Fi reach this computer. That's why
    # debug mode is OFF unless you ask for it: Flask's debugger lets anyone who
    # can reach the page run any code on this computer. Turn it on (FLASK_DEBUG=1
    # in .env) only on a network you trust.
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true")
    app.run(host="0.0.0.0", port=8000, debug=debug)
