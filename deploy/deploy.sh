#!/usr/bin/env bash
# Build and start the production stack, then check that it really works.
# Run it on the server, from anywhere inside the cloned repository:  ./deploy/deploy.sh
# Update the code first with:  git pull --ff-only
set -euo pipefail

cd "$(dirname "$0")/.."

COMPOSE_FILE="deploy/docker-compose.prod.yml"
ENV_FILE="${ENV_FILE:-backend/.env}"
API_URL="${API_URL:-http://127.0.0.1:8000}"

if [ ! -f "$ENV_FILE" ]; then
  echo "Missing $ENV_FILE: create it on the server first (see docs/deploy.md)." >&2
  exit 1
fi

# The image has no .git folder, so the commit hash is passed in and shown by /version.
GIT_COMMIT="$(git rev-parse --short HEAD)"
export GIT_COMMIT
echo "Deploying commit $GIT_COMMIT"

docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" up -d --build

# The API runs migrations before it starts listening, so give it some time.
echo "Waiting for /health/ready ..."
ready=""
for _ in $(seq 1 30); do
  if body="$(curl -fsS --max-time 5 "$API_URL/health/ready" 2>/dev/null)"; then
    ready="$body"
    break
  fi
  sleep 2
done
if [ -z "$ready" ]; then
  echo "The API did not become ready in 60 seconds. Last log lines:" >&2
  docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" logs --tail 30 api >&2
  exit 1
fi
echo "ready: $ready"

version="$(curl -fsS --max-time 5 "$API_URL/version")"
echo "version: $version"
# "unknown" would mean GIT_COMMIT did not reach the container.
case "$version" in
  *'"git_commit":"unknown"'* | *'"git_commit":""'*)
    echo "git_commit is unknown: the commit hash did not reach the container." >&2
    exit 1
    ;;
esac
case "$version" in
  *"\"git_commit\":\"$GIT_COMMIT\""*) ;;
  *)
    echo "git_commit differs from $GIT_COMMIT: an old container is still running?" >&2
    exit 1
    ;;
esac

echo "Deployed $GIT_COMMIT successfully."
