#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INV="${ROOT_DIR}/inventory/devices.json"

SSH_KEY="${SSH_KEY:-$HOME/.ssh/gns3_lab}"
SSH_OPTS=(
  -i "${SSH_KEY}"
  -o StrictHostKeyChecking=accept-new
  -o UserKnownHostsFile="$HOME/.ssh/known_hosts"
  -o ServerAliveInterval=15
  -o ServerAliveCountMax=3
)
RSYNC_SSH="ssh ${SSH_OPTS[*]}"

require_cmd() { command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 1; }; }
require_cmd ssh
require_cmd rsync
require_cmd python3
require_cmd date

SCENARIO_REL="${1:-traffic/scenarios/scenario3.json}"
RUN_ID="${2:-run_$(date +%Y%m%d_%H%M%S)}"

RESULTS_DIR="${ROOT_DIR}/results/${RUN_ID}"
mkdir -p "${RESULTS_DIR}"

echo "[run] scenario=${SCENARIO_REL}"
echo "[run] run_id=${RUN_ID}"
echo "[run] results_dir=${RESULTS_DIR}"

# -------- inventory helpers (python stdlib) --------
get_device_by_tag() {
  local tag="$1"
  python3 - "$INV" "$tag" <<'PY'
import json, sys
inv = json.load(open(sys.argv[1]))
tag = sys.argv[2]
for d in inv["devices"]:
    if tag in d.get("tags", []):
        print(d["name"], d["user"], d["ip"], d["dest"], d["push"])
        sys.exit(0)
sys.exit(1)
PY
}

get_devices_by_tag() {
  local tag="$1"
  python3 - "$INV" "$tag" <<'PY'
import json, sys
inv = json.load(open(sys.argv[1]))
tag = sys.argv[2]
found = 0
for d in inv["devices"]:
    if tag in d.get("tags", []):
        print(d["name"], d["user"], d["ip"], d["dest"], d["push"])
        found += 1
if found == 0:
    sys.exit(1)
PY
}

read -r S_NAME S_USER S_IP S_DEST S_PUSH < <(get_device_by_tag sender)
read -r R_NAME R_USER R_IP R_DEST R_PUSH < <(get_device_by_tag receiver)

echo "[run] sender=${S_NAME} ${S_USER}@${S_IP}:${S_DEST}"
echo "[run] receiver=${R_NAME} ${R_USER}@${R_IP}:${R_DEST}"

# -------- 1) push latest files everywhere --------
echo "[run] pushing repo content to devices..."
bash "${ROOT_DIR}/deploy/push_all.sh"

# -------- 2) apply QoS on all dist routers --------
echo "[run] applying QoS policy on dist routers..."
while read -r D_NAME D_USER D_IP D_DEST D_PUSH; do
  echo "  - ${D_NAME} ${D_USER}@${D_IP}"
  ssh "${SSH_OPTS[@]}" "${D_USER}@${D_IP}" \
    "python3 '${D_DEST}/apply.py' '${D_DEST}/policy.json'"
done < <(get_devices_by_tag dist)

# -------- 3) start receiver (remote background) --------
echo "[run] starting receiver on ${R_NAME}..."
# Ensure logs dir exists and truncate old receiver log
ssh "${SSH_OPTS[@]}" "${R_USER}@${R_IP}" "mkdir -p '${R_DEST}/logs' && rm -f '${R_DEST}/logs/receiver.jsonl'"

# Start receiver in background, capture PID
RX_CMD="cd '${R_DEST}' && nohup env PYTHONDONTWRITEBYTECODE=1 doas python3 receiver.py --out ./logs/receiver.jsonl --truncate --report-interval 1 --duration 90 > ./logs/receiver.stdout 2>&1 & echo \$!"
RX_PID="$(ssh "${SSH_OPTS[@]}" "${R_USER}@${R_IP}" "${RX_CMD}")"
echo "[run] receiver pid=${RX_PID}"

# -------- 4) run sender scenario --------
echo "[run] running sender scenario on ${S_NAME}..."
ssh "${SSH_OPTS[@]}" "${S_USER}@${S_IP}" "mkdir -p '${S_DEST}/logs' && rm -f '${S_DEST}/logs/sender.jsonl'"

# Copy scenario to results (local record)
cp -f "${ROOT_DIR}/${SCENARIO_REL}" "${RESULTS_DIR}/scenario.json"

# Run sender (foreground)
TX_CMD="cd '${S_DEST}' && env PYTHONDONTWRITEBYTECODE=1 doas python3 run.py --scenario './scenarios/$(basename "${SCENARIO_REL}")' --out ./logs/sender.jsonl --stats-interval 1"
ssh "${SSH_OPTS[@]}" "${S_USER}@${S_IP}" "${TX_CMD}"

echo "[run] sender finished. waiting briefly for receiver to flush..."
sleep 2

# -------- 5) snapshot QoS stats --------
echo "[run] collecting QoS snapshots..."
while read -r D_NAME D_USER D_IP D_DEST D_PUSH; do
  ssh "${SSH_OPTS[@]}" "${D_USER}@${D_IP}" \
    "python3 '${D_DEST}/show.py' --iface eth2" \
    > "${RESULTS_DIR}/${D_NAME}_qos_eth2.json" || true
done < <(get_devices_by_tag dist)

# -------- 6) pull logs/results --------
echo "[run] pulling logs into ${RESULTS_DIR}..."
# Pull sender logs
rsync -av -e "${RSYNC_SSH}" "${S_USER}@${S_IP}:${S_DEST}/logs/" "${RESULTS_DIR}/${S_NAME}_logs/" || true
# Pull receiver logs
rsync -av -e "${RSYNC_SSH}" "${R_USER}@${R_IP}:${R_DEST}/logs/" "${RESULTS_DIR}/${R_NAME}_logs/" || true

echo "[run] done ✅"
echo "[run] results saved: ${RESULTS_DIR}"
