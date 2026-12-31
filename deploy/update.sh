#!/bin/bash
# Continuous deployment, pull-based. Cron runs this every 5 minutes on the server.
# It deploys a new commit on main only after every GitHub Actions check on that commit has passed,
# so the server never needs an open SSH port for GitHub. If the new version is unhealthy, it rolls back.
set -uo pipefail
REPO=/home/azureuser/AI-Operations-Intelligence
LOG=/home/azureuser/deploy.log
API="https://api.github.com/repos/lavanyhub/AI-Operations-Intelligence/commits"
exec 9>/tmp/novaflow-deploy.lock
flock -n 9 || exit 0                                   # a deploy is already running

cd "$REPO"
sudo -u azureuser git fetch -q origin main || exit 0
NEW=$(git rev-parse origin/main)
OLD=$(git rev-parse HEAD)
[ "$NEW" = "$OLD" ] && exit 0

STATE=$(curl -fsS "$API/$NEW/check-runs" | python3 -c '
import json, sys
runs = json.load(sys.stdin).get("check_runs", [])
if not runs or any(r["status"] != "completed" for r in runs):
    print("pending")
else:
    print("ok" if all(r["conclusion"] in ("success", "skipped", "neutral") for r in runs) else "failed")')
[ "$STATE" = "pending" ] && exit 0
if [ "$STATE" != "ok" ]; then
  grep -q "skip $NEW" "$LOG" || echo "$(date -Is) skip $NEW: checks $STATE" >> "$LOG"
  exit 0
fi

healthy() {
  for i in $(seq 1 30); do
    docker compose exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)" \
      >/dev/null 2>&1 && return 0
    sleep 5
  done
  return 1
}

echo "$(date -Is) deploying $NEW (was $OLD)" >> "$LOG"
sudo -u azureuser git reset -q --hard "$NEW"
cd deploy
export APP_VERSION=$(git rev-parse --short HEAD)
if docker compose up -d --build --remove-orphans >> "$LOG" 2>&1 && healthy; then
  echo "$(date -Is) deployed $APP_VERSION, healthy" >> "$LOG"
else
  echo "$(date -Is) $NEW unhealthy, rolling back to $OLD" >> "$LOG"
  cd "$REPO" && sudo -u azureuser git reset -q --hard "$OLD" && cd deploy
  APP_VERSION=$(git rev-parse --short HEAD) docker compose up -d --build --remove-orphans >> "$LOG" 2>&1
fi
