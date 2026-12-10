#!/usr/bin/env bash
#
# deploy.sh - put a released version of VEX Watch live on the PRODUCTION server.
#             (Mr. Alden only. Students use test-deploy.sh on the test server.)
#
#   ./deploy/deploy.sh                deploy the newest release tag (e.g. v1.3)
#   ./deploy/deploy.sh v1.2           deploy a specific release tag
#   ./deploy/deploy.sh main           deploy the tip of main (no tag)
#   ./deploy/deploy.sh rollback       go back to the version that ran before
#   ./deploy/deploy.sh status         what's running, and which version
#   ./deploy/deploy.sh logs           follow the live app's log
#   ./deploy/deploy.sh history        recent deploys
#
#   Add --demo to any of the above to manage the always-on DEMO copy instead
#   (demo mode, no API key, its own port). E.g.:  ./deploy/deploy.sh --demo v1.3
#
# Releasing a version (on your laptop, after merging into main):
#   git tag v1.3 && git push origin v1.3
#
# Setup (once): the real settings live OUTSIDE the repo, so git can never
# touch or publish them:
#   ~/vexwatch/live.env   DEMO_MODE=false, VEX_API_TOKEN=..., TEAM_PATTERN=169*, ...
#   ~/vexwatch/demo.env   (optional) DEMO_SPEED, DEMO_START, TEAM_PATTERN
#   chmod 600 ~/vexwatch/live.env
#
# Each deploy: check the code is clean -> run tests -> build -> start a trial
# copy on a spare port -> only if the trial answers, swap it in for the live one.

set -euo pipefail

CONF_DIR="${VEXWATCH_CONF:-$HOME/vexwatch}"
LIVE_PORT="${LIVE_PORT:-8080}"
DEMO_PORT="${DEMO_PORT:-8081}"
TRIAL_PORT="${TRIAL_PORT:-18080}"
KEEP_IMAGES=5

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[1;32m%s\033[0m\n' "$*"; }
warn() { printf '\033[1;33mWARNING: %s\033[0m\n' "$*"; }
die()  { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

# ---- which copy are we managing? ------------------------------------------------
INSTANCE=live
ARGS=()
for a in "$@"; do
    if [[ "$a" == "--demo" ]]; then INSTANCE=demo; else ARGS+=("$a"); fi
done
set -- "${ARGS[@]+"${ARGS[@]}"}"

NAME="vexwatch-${INSTANCE}"
REPO_IMAGE="vexwatch-prod"
ENV_FILE="${CONF_DIR}/${INSTANCE}.env"
STATE_DIR="${CONF_DIR}/state"
HISTORY="${CONF_DIR}/deploy-history.log"
if [[ "$INSTANCE" == live ]]; then PORT="$LIVE_PORT"; FLAG=""; else PORT="$DEMO_PORT"; FLAG=" --demo"; fi

# ---- safety checks -----------------------------------------------------------------
[[ "$EUID" -ne 0 ]] || die "Run this as yourself, not with sudo."
[[ -f Dockerfile && -f app.py ]] || die "Run this from the top folder of the production clone."
mkdir -p "$STATE_DIR"
if docker info >/dev/null 2>&1; then DOCKER=(docker); else DOCKER=(sudo docker); fi

current_image()  { cat "${STATE_DIR}/${INSTANCE}.current"  2>/dev/null || true; }
previous_image() { cat "${STATE_DIR}/${INSTANCE}.previous" 2>/dev/null || true; }

wait_healthy() {   # port, seconds
    for _ in $(seq 1 "$2"); do
        curl -fs "http://localhost:$1/healthz" >/dev/null 2>&1 && return 0
        sleep 1
    done
    return 1
}

check_env() {
    [[ "$INSTANCE" == live ]] || return 0
    [[ -f "$ENV_FILE" ]] || die "Missing $ENV_FILE (see Setup at the top of this script)."
    grep -qE '^DEMO_MODE=false' "$ENV_FILE" || die "$ENV_FILE must contain DEMO_MODE=false."
    grep -qE '^VEX_API_TOKEN=.+' "$ENV_FILE" || die "$ENV_FILE has no VEX_API_TOKEN."
    if [[ "$(stat -c %a "$ENV_FILE")" != "600" ]]; then
        warn "$ENV_FILE can be read by other accounts. Fix with: chmod 600 $ENV_FILE"
    fi
}

env_args() {   # prints the docker options that pass settings in
    if [[ "$INSTANCE" == live ]]; then
        printf '%s\n' --env-file "$ENV_FILE"
    else
        [[ -f "$ENV_FILE" ]] && printf '%s\n' --env-file "$ENV_FILE"
        printf '%s\n' -e DEMO_MODE=true -e VEX_API_TOKEN=
    fi
}

# Start a container from an image. Usage: run_container <name> <port> <image> <restart-policy>
run_container() {
    local name="$1" port="$2" image="$3" restart="$4"
    local -a envs
    mapfile -t envs < <(env_args)
    "${DOCKER[@]}" rm -f "$name" >/dev/null 2>&1 || true
    "${DOCKER[@]}" run -d --name "$name" --restart "$restart" \
        -p "${port}:8000" --memory 512m --cpus 1 \
        --label "vexwatch.instance=${INSTANCE}" \
        "${envs[@]}" "$image" >/dev/null
}

# Trial run on a spare port, then swap into the live slot.
promote() {
    local image="$1" label="$2"
    local trial="${NAME}-trial"

    step "Trial run of $label on port $TRIAL_PORT"
    run_container "$trial" "$TRIAL_PORT" "$image" no
    if ! wait_healthy "$TRIAL_PORT" 30; then
        "${DOCKER[@]}" logs --tail 40 "$trial" || true
        "${DOCKER[@]}" rm -f "$trial" >/dev/null 2>&1 || true
        die "The new version didn't start. The live copy was NOT touched."
    fi
    if [[ "$INSTANCE" == live ]]; then
        # A real request through to the VEX API. A failure here is a warning, not
        # a stop: the API might just be having a bad moment.
        code="$(curl -s -o /dev/null -w '%{http_code}' "http://localhost:${TRIAL_PORT}/api/events" || true)"
        if [[ "$code" == 200 ]]; then ok "Trial copy reached the VEX API."
        else warn "Trial copy got HTTP $code asking the VEX API for events. Check the token/API after deploying."
        fi
    fi
    "${DOCKER[@]}" rm -f "$trial" >/dev/null

    step "Swap into port $PORT"
    run_container "$NAME" "$PORT" "$image" unless-stopped
    wait_healthy "$PORT" 30 || die "Live copy didn't come up! Try: ./deploy/deploy.sh${FLAG} rollback"

    local cur; cur="$(current_image)"
    if [[ -n "$cur" && "$cur" != "$image" ]]; then echo "$cur" > "${STATE_DIR}/${INSTANCE}.previous"; fi
    echo "$image" > "${STATE_DIR}/${INSTANCE}.current"
    printf '%s  %-5s %-22s by %s\n' "$(date '+%Y-%m-%d %H:%M')" "$INSTANCE" "$label" "$(id -un)" >> "$HISTORY"
    ok "$INSTANCE is now running $label on port $PORT."
}

# ---- commands -------------------------------------------------------------------------
case "${1:-latest}" in
    status)
        "${DOCKER[@]}" ps -a --filter "name=^${NAME}$" --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
        echo "Current:  $(current_image)"
        echo "Previous: $(previous_image)"
        exit 0 ;;
    logs)
        exec "${DOCKER[@]}" logs -f --tail 100 "$NAME" ;;
    history)
        tail -n 20 "$HISTORY" 2>/dev/null || echo "No deploys yet."
        exit 0 ;;
    rollback)
        check_env
        prev="$(previous_image)"
        [[ -n "$prev" ]] || die "No previous version recorded for $INSTANCE."
        "${DOCKER[@]}" image inspect "$prev" >/dev/null 2>&1 || die "Image $prev is gone; deploy that tag again instead."
        promote "$prev" "${prev#*:} (rollback)"
        exit 0 ;;
esac

# ---- deploy a version ------------------------------------------------------------------
REF="${1:-latest}"

check_env

step "Code"
[[ -z "$(git status --porcelain)" ]] || die "This clone has local changes. Production should only run what's on GitHub:
$(git status --short)"
git fetch --quiet --tags --prune origin

if [[ "$REF" == latest ]]; then
    REF="$(git tag --list 'v*' --sort=-v:refname | head -n 1)"
    [[ -n "$REF" ]] || die "No release tags yet. Tag one on your laptop: git tag v1.0 && git push origin v1.0"
fi

if [[ "$REF" == main ]]; then
    git checkout --quiet main
    git pull --quiet --ff-only origin main
    LABEL="main-$(git rev-parse --short HEAD)"
else
    git rev-parse --verify --quiet "refs/tags/$REF" >/dev/null || die "No tag '$REF'. Tags: $(git tag --list 'v*' | tr '\n' ' ')"
    git -c advice.detachedHead=false checkout --quiet "$REF"
    LABEL="$REF"
fi
COMMIT="$(git rev-parse --short HEAD)"
echo "Deploying $LABEL (commit $COMMIT: $(git log -1 --pretty=%s)) as $INSTANCE"

IMAGE="${REPO_IMAGE}:${LABEL}"

step "Tests"
"${DOCKER[@]}" build --quiet --target test -t "${REPO_IMAGE}:test" . >/dev/null \
    || die "Tests failed. Nothing was changed. (Rerun 'docker build --target test .' to see why.)"
ok "All tests passed."

step "Build"
"${DOCKER[@]}" build --quiet --target app --label "vexwatch.version=$LABEL" --label "vexwatch.commit=$COMMIT" \
    -t "$IMAGE" . >/dev/null || die "Build failed. Nothing was changed."
ok "Built $IMAGE"

promote "$IMAGE" "$LABEL"

# Keep the newest few release images (for rollback); remove older ones.
"${DOCKER[@]}" images "$REPO_IMAGE" --format '{{.CreatedAt}}\t{{.Repository}}:{{.Tag}}' \
    | sort -r | awk -F'\t' '{print $2}' | grep -v ':test$' \
    | tail -n +$((KEEP_IMAGES + 1)) \
    | grep -vxF -e "$(current_image)" -e "$(previous_image)" \
    | xargs -r "${DOCKER[@]}" rmi >/dev/null 2>&1 || true

echo
echo "  Address on this network:  http://$(hostname -I | awk '{print $1}'):${PORT}"
