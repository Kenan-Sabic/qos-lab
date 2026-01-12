#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INV="${ROOT_DIR}/inventory/devices.json"

# Change this if you used a different key file
SSH_KEY="${SSH_KEY:-$HOME/.ssh/gns3_lab}"

SSH_OPTS=(
  -i "${SSH_KEY}"
  -o StrictHostKeyChecking=accept-new
  -o UserKnownHostsFile="$HOME/.ssh/known_hosts"
  -o ServerAliveInterval=15
  -o ServerAliveCountMax=3
)

RSYNC_SSH="ssh ${SSH_OPTS[*]}"

LOCAL_QOS="${ROOT_DIR}/qos/"
LOCAL_TRAFFIC="${ROOT_DIR}/traffic/"

require_cmd() { command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 1; }; }
require_cmd ssh
require_cmd rsync
require_cmd python3

mapfile -t DEVLINES < <(python3 - "$INV" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
for d in data["devices"]:
    print("\t".join([
        d["name"],
        d["user"],
        d["ip"],
        d["dest"],
        d["push"],
        ",".join(d.get("tags", []))
    ]))
PY
)

echo "[push] devices loaded: ${#DEVLINES[@]}"
if [[ ${#DEVLINES[@]} -eq 0 ]]; then
  echo "No devices found in ${INV}" >&2
  exit 1
fi

for line in "${DEVLINES[@]}"; do
  IFS=$'\t' read -r name user ip dest push tags <<<"$line"
  target="${user}@${ip}"

  echo "==> [push] ${name} ${target}:${dest} (${push}) tags=[${tags}]"

  # Ensure destination exists
  ssh "${SSH_OPTS[@]}" "${target}" "mkdir -p '${dest}'"

  if [[ "${push}" == "qos" ]]; then
    rsync -av --delete -e "${RSYNC_SSH}" "${LOCAL_QOS}" "${target}:${dest}/"
    ssh "${SSH_OPTS[@]}" "${target}" "chmod +x '${dest}'/*.py 2>/dev/null || true"
  elif [[ "${push}" == "traffic" ]]; then
    rsync -av --delete -e "${RSYNC_SSH}" \
    --exclude '__pycache__/' \
    --exclude '*.pyc' \
    --exclude 'logs/' \
   "${LOCAL_TRAFFIC}" "${target}:${dest}/"
    ssh "${SSH_OPTS[@]}" "${target}" "chmod +x '${dest}'/*.py 2>/dev/null || true"
  else
    echo "Unknown push type '${push}' for ${name}" >&2
    exit 1
  fi

  echo "[push] OK: ${name}"
done

echo "All pushes complete."
