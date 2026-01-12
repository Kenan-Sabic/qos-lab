#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INV="${ROOT_DIR}/inventory/devices.json"

RUN_ID="${1:-run_$(date +%Y%m%d_%H%M%S)}"
OUT_DIR="${ROOT_DIR}/results/${RUN_ID}"
mkdir -p "${OUT_DIR}"

require_cmd() { command -v "$1" >/dev/null 2>&1 || { echo "Missing required command: $1" >&2; exit 1; }; }
require_cmd ssh
require_cmd rsync
require_cmd python3

read_inventory() {
python3 - <<'PY' "$INV"
import json, sys
data = json.load(open(sys.argv[1]))
for d in data["devices"]:
    print(d["name"], d["user"], d["ip"], d["dest"], d["push"], d.get("role",""))
PY
}

while read -r name user ip dest push role; do
  echo "==> [pull] ${name} ${user}@${ip}"

  mkdir -p "${OUT_DIR}/${name}"

  if [[ "${push}" == "traffic" ]]; then
    # Pull logs if present
    rsync -av "${user}@${ip}:${dest}/logs/" "${OUT_DIR}/${name}/logs/" 2>/dev/null || true
    # Pull jsonl if logs dir differs
    rsync -av "${user}@${ip}:${dest}/" "${OUT_DIR}/${name}/traffic_snapshot/" \
      --include='*.jsonl' --include='logs/***' --exclude='*' 2>/dev/null || true
  elif [[ "${push}" == "qos" ]]; then
    # Snapshot QoS stats (if show.py exists)
    ssh "${user}@${ip}" "test -f '${dest}/show.py' && python3 '${dest}/show.py' --iface eth2" \
      > "${OUT_DIR}/${name}/qos_eth2.json" 2>/dev/null || true

    rsync -av "${user}@${ip}:${dest}/policy.json" "${OUT_DIR}/${name}/policy.json" 2>/dev/null || true
    rsync -av "${user}@${ip}:/etc/frr/frr.conf" "${OUT_DIR}/${name}/frr.conf" 2>/dev/null || true
  fi

  echo "[pull] OK: ${name}"
done < <(read_inventory)

echo "Results saved to: ${OUT_DIR}"
