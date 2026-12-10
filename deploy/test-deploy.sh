#!/usr/bin/env bash
#
# test-deploy.sh - build, test and run YOUR copy of VEX Watch on the test server.
#
#   ./deploy/test-deploy.sh            pull, test, build, (re)start your copy
#   ./deploy/test-deploy.sh --no-pull  same, but use the code as it is now
#   ./deploy/test-deploy.sh status     is your copy running?
#   ./deploy/test-deploy.sh logs       show your copy's log (Ctrl+C to stop)
#   ./deploy/test-deploy.sh stop       stop and remove your copy
#
# Ground rules this script enforces:
#   * You only ever touch YOUR container: vexwatch-<your username>
#   * You use YOUR port from deploy/ports.txt
#   * The test server always runs in DEMO mode, with no API key
#   * Your container gets a memory and CPU limit, so one bug can't sink the server
#
# Run it from the top folder of the project, as yourself (NOT with sudo).

set -euo pipefail

APP=vexwatch
ME="$(id -un)"
NAME="${APP}-${ME}"
IMAGE="${APP}:${ME}"
PORTS_FILE="deploy/ports.txt"

# ---- pretty output --------------------------------------------------------
step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[1;32m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33mWARNING: %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# ---- safety checks ---------------------------------------------------------
[[ "$EUID" -ne 0 ]] || die "Don't run this with sudo. Run it as yourself: ./deploy/test-deploy.sh"
[[ -f Dockerfile && -f app.py ]] || die "Run this from the project's top folder (the one with app.py)."

# Use Docker directly if we're allowed to; otherwise go through sudo for Docker only.
if docker info >/dev/null 2>&1; then
    DOCKER=(docker)
else
    DOCKER=(sudo docker)
fi

# Find this student's port
PORT="$(awk -v u="$ME" '$1 == u { print $2 }' "$PORTS_FILE" 2>/dev/null || true)"
[[ -n "$PORT" ]] || die "No port for '$ME' in $PORTS_FILE. Ask Mr. Alden to add you."
[[ "$PORT" =~ ^80[0-9][0-9]$ ]] || die "Port '$PORT' in $PORTS_FILE isn't between 8000 and 8099."

server_ip() { hostname -I 2>/dev/null | awk '{ print $1 }'; }

# ---- small commands ----------------------------------------------------------
case "${1:-up}" in
    status)
        "${DOCKER[@]}" ps -a --filter "name=^${NAME}$" \
            --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
        exit 0 ;;
    logs)
        exec "${DOCKER[@]}" logs -f --tail 50 "$NAME" ;;
    stop)
        "${DOCKER[@]}" rm -f "$NAME" >/dev/null 2>&1 && ok "Stopped $NAME." || ok "$NAME wasn't running."
        exit 0 ;;
    up|--no-pull)
        ;;
    *)
        die "Unknown command '$1'. Use: (nothing), --no-pull, status, logs, stop" ;;
esac

# ---- 1. get the latest code ----------------------------------------------------
step "Code"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
echo "Branch: $BRANCH"
if [[ -n "$(git status --porcelain)" ]]; then
    warn "You have changes that aren't committed. They WILL be included in this build:"
    git status --short
fi
if [[ "${1:-up}" != "--no-pull" ]]; then
    git pull --ff-only || die "git pull failed. Commit or stash your changes, or sort out the merge, then try again."
fi
COMMIT="$(git rev-parse --short HEAD)"
echo "Building commit $COMMIT: $(git log -1 --pretty=%s)"

# ---- 2. run the tests (the build stops here if any test fails) ----------------
step "Tests"
"${DOCKER[@]}" build --target test --label "owner=$ME" -t "${IMAGE}-test" . \
    || die "Tests failed (or the build broke). Read the messages above, fix, and run again."
ok "All tests passed."

# ---- 3. build the app image ----------------------------------------------------
step "Build"
"${DOCKER[@]}" build --target app --label "owner=$ME" --label "commit=$COMMIT" -t "$IMAGE" . \
    || die "Docker build failed. Read the messages above."

# ---- 4. replace YOUR running copy ----------------------------------------------
step "Start"
"${DOCKER[@]}" rm -f "$NAME" >/dev/null 2>&1 || true

ENV_ARGS=()
[[ -f .env ]] && ENV_ARGS=(--env-file .env)

"${DOCKER[@]}" run -d \
    --name "$NAME" \
    --label "owner=$ME" \
    -p "${PORT}:8000" \
    --memory 256m --cpus 0.5 \
    "${ENV_ARGS[@]}" \
    -e DEMO_MODE=true \
    -e VEX_API_TOKEN= \
    "$IMAGE" >/dev/null

# ---- 5. make sure it actually answers --------------------------------------------
step "Check"
for _ in $(seq 1 20); do
    if curl -fs "http://localhost:${PORT}/healthz" >/dev/null 2>&1; then
        ok "Your copy is running (commit $COMMIT, demo mode)."
        echo
        echo "  Open in Chrome:  http://$(server_ip):${PORT}"
        echo "  See its log:     ./deploy/test-deploy.sh logs"
        echo "  Stop it:         ./deploy/test-deploy.sh stop"
        # Tidy up: remove YOUR old, unused images (never anyone else's)
        "${DOCKER[@]}" image prune -f --filter "label=owner=$ME" >/dev/null 2>&1 || true
        exit 0
    fi
    sleep 1
done

echo
"${DOCKER[@]}" logs --tail 40 "$NAME" || true
die "The app started but isn't answering on port $PORT. The log above should say why."
