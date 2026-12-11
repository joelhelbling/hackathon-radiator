#!/bin/bash
# Push the code to the Pi, (re)configure it, and check it is serving.
#   deploy/deploy.sh [ssh-host] [--restart-kiosk]
set -euo pipefail
HOST=paperhat
ARGS=()
for arg in "$@"; do
  case "$arg" in --*) ARGS+=("$arg");; *) HOST="$arg";; esac
done
cd "$(dirname "$0")/.."

ssh "$HOST" 'sudo install -d -o pi -g pi /opt/hackathon-radiator'
rsync -az --delete --exclude __pycache__ --exclude '*.pyc' \
  radiator deploy eink "$HOST":/opt/hackathon-radiator/
ssh "$HOST" sudo /opt/hackathon-radiator/deploy/setup-pi.sh "${ARGS[@]+"${ARGS[@]}"}"

echo -n "health: "
ssh "$HOST" 'for i in $(seq 1 30); do curl -sf http://localhost/healthz && exit 0; sleep 1; done; echo "NOT RESPONDING"; sudo journalctl -u hackathon-radiator -n 20 --no-pager; exit 1'
echo
