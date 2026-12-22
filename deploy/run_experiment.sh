#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INV="${ROOT_DIR}/inventory/devices.json"
CONTROLLER_PID=""

# Defaults (env MODE still supported)
MODE="${MODE:-qos}"
SCENARIO_REL="traffic/scenarios/scenario3.json"
RUN_HINT=""
NOTES=""

# Parse args
pos=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)     MODE="$2"; shift 2;;
    --scenario) SCENARIO_REL="$2"; shift 2;;
    --run-id|--id|--label) RUN_HINT="$2"; shift 2;;
    --notes)    NOTES="$2"; shift 2;;
    --) shift; break;;
    -*)
      echo "[run] ERROR: unknown flag: $1" >&2
      exit 1
      ;;
    *)
      # Positional: <scenario_rel> [run_hint] [notes]
      if [[ $pos -eq 0 ]]; then
        SCENARIO_REL="$1"
      elif [[ $pos -eq 1 ]]; then
        RUN_HINT="$1"
      elif [[ $pos -eq 2 ]]; then
        NOTES="$1"
      else
        echo "[run] ERROR: too many positional args: $1" >&2
        exit 1
      fi
      pos=$((pos+1))
      shift
      ;;
  esac
done


# Validate mode once (after parsing)
if [[ "${MODE}" != "qos" && "${MODE}" != "baseline" && "${MODE}" != "controller" ]]; then
  echo "[run] ERROR: --mode must be qos|baseline|controller (got: ${MODE})" >&2
  exit 1
fi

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
command -v git >/dev/null 2>&1 || echo "[run] warning: git not found; metadata will use nogit"

# --- git info (best-effort) ---
GIT_COMMIT="$(git -C "${ROOT_DIR}" rev-parse --short HEAD 2>/dev/null || echo 'nogit')"
if git -C "${ROOT_DIR}" diff --quiet 2>/dev/null && git -C "${ROOT_DIR}" diff --cached --quiet 2>/dev/null; then
  GIT_DIRTY="false"
else
  GIT_DIRTY="true"
fi

# --- scenario short name ---
SCENARIO_BASE="$(basename "${SCENARIO_REL}" .json)"   # scenario2

# --- link rate (source of truth: policy.json link_mbit if present; else 200) ---
LINK_MBIT="$(python3 - <<PY
import json, sys
p='${ROOT_DIR}/qos/policy.json'
try:
    d=json.load(open(p))
    print(int(d.get('link_mbit', 200)))
except Exception:
    print(200)
PY
)"

# --- timestamp ---
TS_ID="$(date +%Y%m%d_%H%M%S)"
TS_ISO="$(date --iso-8601=seconds)"

# --- label sanitization (optional) ---
sanitize_label() {
  # lowercase, replace spaces and bad chars with underscore, trim underscores
  echo "$1" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/_/g; s/^_+|_+$//g'
}

LABEL=""
RUN_ID=""

if [[ -z "${RUN_HINT}" ]]; then
  # fully auto
  RUN_ID="${TS_ID}__${MODE}__${SCENARIO_BASE}__link${LINK_MBIT}__${GIT_COMMIT}"
elif [[ "${RUN_HINT}" == *"__"* ]]; then
  # treat as explicit run_id
  RUN_ID="${RUN_HINT}"
else
  # treat as label
  LABEL="$(sanitize_label "${RUN_HINT}")"
  if [[ -n "${LABEL}" ]]; then
    RUN_ID="${TS_ID}__${MODE}__${SCENARIO_BASE}__link${LINK_MBIT}__${GIT_COMMIT}__${LABEL}"
  else
    RUN_ID="${TS_ID}__${MODE}__${SCENARIO_BASE}__link${LINK_MBIT}__${GIT_COMMIT}"
  fi
fi

RESULTS_DIR="${ROOT_DIR}/results/${RUN_ID}"
mkdir -p "${RESULTS_DIR}"

echo "[run] scenario=${SCENARIO_REL}"
echo "[run] mode=${MODE}"
echo "[run] run_id=${RUN_ID}"
echo "[run] results_dir=${RESULTS_DIR}"
echo "[run] git_commit=${GIT_COMMIT} dirty=${GIT_DIRTY}"
echo "[run] notes=${NOTES}"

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

# --- scenario duration (single source of truth: scenario.json duration_s) ---
SCENARIO_PATH="${ROOT_DIR}/${SCENARIO_REL}"

SCENARIO_DURATION_S="$(python3 - <<PY
import json, sys
p='${SCENARIO_PATH}'
try:
    d=json.load(open(p))
    print(int(d["duration_s"]))
except Exception as e:
    print(f"ERROR: failed to read duration_s from {p}: {e}", file=sys.stderr)
    sys.exit(1)
PY
)"

SCENARIO_INFO="$(python3 - <<PY
import json, sys
p='${SCENARIO_PATH}'
try:
    d=json.load(open(p))
    duration = int(d["duration_s"])
    max_end = 0
    for i, f in enumerate(d.get("flows", [])):
        start = float(f.get("start_offset_s", 0))
        fdur = float(f.get("duration_s", duration))
        end = start + fdur
        if end > max_end:
            max_end = end
    if max_end > duration:
        print(f"ERROR: scenario duration_s={duration} but max flow end is {max_end}", file=sys.stderr)
        sys.exit(2)
    print(duration)
except Exception as e:
    print(f"ERROR: failed to validate scenario {p}: {e}", file=sys.stderr)
    sys.exit(1)
PY
)"
SCENARIO_DURATION_S="${SCENARIO_INFO}"

# extra time for receiver final flush / late packets
RECEIVER_FLUSH_MARGIN_S="${RECEIVER_FLUSH_MARGIN_S:-5}"
RECEIVER_DURATION_S="$((SCENARIO_DURATION_S + RECEIVER_FLUSH_MARGIN_S))"

echo "[run] scenario_duration_s=${SCENARIO_DURATION_S}"
echo "[run] receiver_duration_s=${RECEIVER_DURATION_S}"


# --- write metadata.json early ---
cat > "${RESULTS_DIR}/metadata.json" <<JSON
{
  "run_id": "${RUN_ID}",
  "timestamp": "${TS_ISO}",
  "mode": "${MODE}",
  "scenario_rel": "${SCENARIO_REL}",
  "git_commit": "${GIT_COMMIT}",
  "git_dirty": ${GIT_DIRTY},
  "inventory_file": "inventory/devices.json",
  "timing": {
    "scenario_duration_s": ${SCENARIO_DURATION_S},
    "receiver_flush_margin_s": ${RECEIVER_FLUSH_MARGIN_S},
    "receiver_duration_s": ${RECEIVER_DURATION_S}
  },
  "notes": $(python3 - <<PY
import json
print(json.dumps("${NOTES}"))
PY
),
  "sender": {
    "name": "${S_NAME}",
    "ip": "${S_IP}",
    "dest": "${S_DEST}"
  },
  "receiver": {
    "name": "${R_NAME}",
    "ip": "${R_IP}",
    "dest": "${R_DEST}"
  }
}
JSON

# -------- 1) push latest files everywhere --------
echo "[run] pushing repo content to devices..."
bash "${ROOT_DIR}/deploy/push_all.sh"

# Save exact scenario/policy used into results for reproducibility
cp -f "${ROOT_DIR}/${SCENARIO_REL}" "${RESULTS_DIR}/scenario.json" || true
cp -f "${ROOT_DIR}/qos/policy.json" "${RESULTS_DIR}/policy.json" || true

# -------- 2) apply/clear QoS on all dist routers --------
# controller mode should start from QoS policy (not baseline shaping)
if [[ "${MODE}" == "qos" || "${MODE}" == "controller" ]]; then
  echo "[run] applying QoS policy on dist routers..."
  while read -r D_NAME D_USER D_IP D_DEST D_PUSH; do
    echo "  - ${D_NAME} ${D_USER}@${D_IP}"
    ssh "${SSH_OPTS[@]}" "${D_USER}@${D_IP}" \
      "python3 '${D_DEST}/apply.py' '${D_DEST}/policy.json'"
      sleep 1
  done < <(get_devices_by_tag dist)
else
  echo "[run] applying baseline shaping on dist routers (HTB+fq_codel)..."
  while read -r D_NAME D_USER D_IP D_DEST D_PUSH; do
    echo "  - ${D_NAME} ${D_USER}@${D_IP}"
    ssh "${SSH_OPTS[@]}" "${D_USER}@${D_IP}" \
      "python3 '${D_DEST}/baseline_htb.py' --iface eth2 --link-mbit ${LINK_MBIT}"
      sleep 1
  done < <(get_devices_by_tag dist)
fi


# -------- 3) start receiver (remote background) --------
echo "[run] starting receiver on ${R_NAME}..."
ssh "${SSH_OPTS[@]}" "${R_USER}@${R_IP}" "mkdir -p '${R_DEST}/logs' && rm -f '${R_DEST}/logs/'*"

RX_CMD="cd '${R_DEST}' && nohup env PYTHONDONTWRITEBYTECODE=1 doas python3 -u receiver.py --out ./logs/receiver.jsonl --truncate --report-interval 1 --duration ${RECEIVER_DURATION_S} > ./logs/receiver.stdout 2>&1 & echo \$!"
RX_PID="$(ssh "${SSH_OPTS[@]}" "${R_USER}@${R_IP}" "${RX_CMD}")"
echo "[run] receiver pid=${RX_PID}"

# -------- 3.5) start controller (local background) --------
if [[ "${MODE}" == "controller" ]]; then
  echo "[run] starting controller (local)..."

  # CONTROLLER_APPLY=0 runs the controller as a dry run (decisions logged, tc untouched)
  CONTROLLER_APPLY="${CONTROLLER_APPLY:-1}"
  CONTROLLER_APPLY_ARGS=()
  if [[ "${CONTROLLER_APPLY}" == "1" ]]; then
    CONTROLLER_APPLY_ARGS=(--apply)
  fi
  echo "[run] controller apply=${CONTROLLER_APPLY}"

  CONTROLLER_STOP_FILE="${RESULTS_DIR}/STOP_CONTROLLER"
  rm -f "${CONTROLLER_STOP_FILE}"

  (
    cd "${ROOT_DIR}" || exit 1
    # Run controller in a new session (new process group) for reliable shutdown.
    exec setsid python3 -u -m controller.main \
      --run-id "${RUN_ID}" \
      --results-dir "${RESULTS_DIR}" \
      --inventory "${INV}" \
      --policy "${ROOT_DIR}/qos/policy.json" \
      --ssh-key "${SSH_KEY}" \
      --ssh-opt "StrictHostKeyChecking=accept-new" \
      --ssh-opt "UserKnownHostsFile=${HOME}/.ssh/known_hosts" \
      --ssh-opt "ServerAliveInterval=15" \
      --ssh-opt "ServerAliveCountMax=3" \
      --strategy "threshold_ewma_v1"\
      --ewma-alpha "0.3"\
      "${CONTROLLER_APPLY_ARGS[@]}" \
      --stop-file "${CONTROLLER_STOP_FILE}" \
      > "${RESULTS_DIR}/controller.stdout" 2>&1
  ) &

  CONTROLLER_PID="$!"
  echo "[run] controller pid=${CONTROLLER_PID}"
fi



# -------- 4) run sender scenario --------
echo "[run] running sender scenario on ${S_NAME}..."
ssh "${SSH_OPTS[@]}" "${S_USER}@${S_IP}" "mkdir -p '${S_DEST}/logs' && rm -f '${S_DEST}/logs/'*"

TX_CMD="cd '${S_DEST}' && env PYTHONDONTWRITEBYTECODE=1 doas python3 run.py --scenario './scenarios/$(basename "${SCENARIO_REL}")' --out ./logs/sender.jsonl --stats-interval 1"
ssh "${SSH_OPTS[@]}" "${S_USER}@${S_IP}" "${TX_CMD}"

echo "[run] sender finished. waiting briefly for receiver to flush..."
sleep 2

# -------- 4.5) stop controller --------
if [[ "${MODE}" == "controller" && -n "${CONTROLLER_PID:-}" ]]; then
  echo "[run] stopping controller pid=${CONTROLLER_PID}..."

  # cooperative shutdown
  if [[ -n "${CONTROLLER_STOP_FILE:-}" ]]; then
    touch "${CONTROLLER_STOP_FILE}" || true
  fi

  # give it a moment to see stop-file
  sleep 1

  # terminate the whole process group (covers ssh children too)
  kill -TERM -- "-${CONTROLLER_PID}" >/dev/null 2>&1 || true
  sleep 1
  kill -KILL -- "-${CONTROLLER_PID}" >/dev/null 2>&1 || true

  # reap it so it doesn't linger as a zombie
  wait "${CONTROLLER_PID}" >/dev/null 2>&1 || true
fi




# -------- 5) snapshot QoS stats --------
echo "[run] collecting QoS snapshots..."
while read -r D_NAME D_USER D_IP D_DEST D_PUSH; do
  ssh "${SSH_OPTS[@]}" "${D_USER}@${D_IP}" \
    "python3 '${D_DEST}/show.py' --iface eth2" \
    > "${RESULTS_DIR}/${D_NAME}_qos_eth2.json" || true
done < <(get_devices_by_tag dist)

# -------- 6) pull logs/results --------
echo "[run] pulling logs into ${RESULTS_DIR}..."
rsync -av -e "${RSYNC_SSH}" "${S_USER}@${S_IP}:${S_DEST}/logs/" "${RESULTS_DIR}/${S_NAME}_logs/" || true
rsync -av -e "${RSYNC_SSH}" "${R_USER}@${R_IP}:${R_DEST}/logs/" "${RESULTS_DIR}/${R_NAME}_logs/" || true

# -------- 7) append a run record (runs/runs.csv) --------
mkdir -p "${ROOT_DIR}/runs"
RUNS_CSV="${ROOT_DIR}/runs/runs.csv"
if [[ ! -f "${RUNS_CSV}" ]]; then
  echo "run_id,timestamp,mode,commit,dirty,scenario,notes" > "${RUNS_CSV}"
fi

NOTES_ESC="${NOTES//\"/\"\"}"
echo "${RUN_ID},${TS_ISO},${MODE},${GIT_COMMIT},${GIT_DIRTY},${SCENARIO_REL},\"${NOTES_ESC}\"" >> "${RUNS_CSV}"
echo "[run] appended ${RUNS_CSV}"

echo "[run] done ✅"
echo "[run] results saved: ${RESULTS_DIR}"
