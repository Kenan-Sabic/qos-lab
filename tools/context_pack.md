#!/usr/bin/env bash
set -euo pipefail

# QoS Lab context dumper (LLM-friendly)
# Usage:
#   bash tools/context_dump.sh            # default: docs + key files
#   bash tools/context_dump.sh --full     # include more code + scripts
#   bash tools/context_dump.sh --runs 2   # include N newest run metadata.json
#   bash tools/context_dump.sh --logs 50  # include last N lines of sender/receiver logs (careful)

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

MAX_DOC_BYTES=20000     # clip each doc to avoid huge pastes
MAX_CODE_BYTES=20000
MAX_JSON_BYTES=20000

RUNS_N=0
LOG_TAIL=0
FULL=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --runs) RUNS_N="${2:-0}"; shift 2 ;;
    --logs) LOG_TAIL="${2:-0}"; shift 2 ;;
    --full) FULL=1; shift ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
done

clip_file () {
  local path="$1"
  local max_bytes="$2"
  if [[ ! -f "$path" ]]; then
    echo "[missing] $path"
    return 0
  fi
  local sz
  sz="$(wc -c < "$path" | tr -d ' ')"
  if (( sz <= max_bytes )); then
    cat "$path"
  else
    # show head+tail around a truncation marker
    local head_bytes=$((max_bytes * 70 / 100))
    local tail_bytes=$((max_bytes - head_bytes))
    head -c "$head_bytes" "$path"
    echo
    echo "----- [TRUNCATED: ${path} is ${sz} bytes, showing head+tail] -----"
    tail -c "$tail_bytes" "$path"
  fi
}

section () {
  local title="$1"
  echo
  echo "================================================================================"
  echo "## ${title}"
  echo "================================================================================"
}

print_file () {
  local label="$1"
  local path="$2"
  local max_bytes="$3"
  section "${label} (${path})"
  echo '```'
  clip_file "$path" "$max_bytes"
  echo
  echo '```'
}

print_json () {
  local label="$1"
  local path="$2"
  local max_bytes="$3"
  section "${label} (${path})"
  echo '```json'
  clip_file "$path" "$max_bytes"
  echo
  echo '```'
}

print_code () {
  local label="$1"
  local path="$2"
  local max_bytes="$3"
  section "${label} (${path})"
  echo '```'
  clip_file "$path" "$max_bytes"
  echo
  echo '```'
}

section "PASTE THIS WHOLE OUTPUT INTO A NEW CHAT AS CONTEXT"
echo "Project: qos-lab"
echo "Root: ${ROOT_DIR}"
echo "Generated: $(date --iso-8601=seconds 2>/dev/null || date)"
echo
echo "What I want from you (assistant):"
echo "- Keep answers grounded in this repo layout"
echo "- Prefer minimal diffs and CLI-first workflow"
echo "- When proposing changes: show exact file+snippet edits"
echo "- Avoid sweeping refactors unless asked"

# Basic tree summary (small)
section "REPO TREE (top level)"
echo '```'
( cd "$ROOT_DIR" && tree --filesfirst -L2 2>/dev/null ) || ( cd "$ROOT_DIR" && find . -maxdepth 2 -print )
echo '```'

# Key docs to load first
print_file "README" "$ROOT_DIR/README.md" "$MAX_DOC_BYTES"

# Docs: include the most important ones by default
DOCS=(
  "docs/PROJECT_OVERVIEW.md"
  "docs/WORKFLOW.md"
  "docs/LAB_TOPOLOGY.md"
  "docs/DEVICE_SETUP.md"
  "docs/EXPERIMENTS.md"
  "docs/TRAFFIC_MODEL.md"
  "docs/ANALYSIS.md"
  "docs/DATASET_SCHEMA.md"
  "docs/CONTROLLER_API.md"
  "docs/ROADMAP.md"
)

for d in "${DOCS[@]}"; do
  print_file "DOC" "$ROOT_DIR/$d" "$MAX_DOC_BYTES"
done

# Key config artifacts
print_json "Inventory" "$ROOT_DIR/inventory/devices.json" "$MAX_JSON_BYTES"
print_json "QoS Policy" "$ROOT_DIR/qos/policy.json" "$MAX_JSON_BYTES"

# Key scripts/code paths
print_code "Runner" "$ROOT_DIR/deploy/run_experiment.sh" "$MAX_CODE_BYTES"
print_code "Deploy (push all)" "$ROOT_DIR/deploy/push_all.sh" "$MAX_CODE_BYTES"
print_code "QoS apply" "$ROOT_DIR/qos/apply.py" "$MAX_CODE_BYTES"
print_code "QoS baseline_htb" "$ROOT_DIR/qos/baseline_htb.py" "$MAX_CODE_BYTES"
print_code "QoS show" "$ROOT_DIR/qos/show.py" "$MAX_CODE_BYTES"

print_code "Traffic sender (run.py)" "$ROOT_DIR/traffic/run.py" "$MAX_CODE_BYTES"
print_code "Traffic receiver" "$ROOT_DIR/traffic/receiver.py" "$MAX_CODE_BYTES"
print_code "Profiles" "$ROOT_DIR/traffic/profiles.py" "$MAX_CODE_BYTES"

print_code "Analyze run" "$ROOT_DIR/analysis/analyze_run.py" "$MAX_CODE_BYTES"
print_code "Compare runs" "$ROOT_DIR/analysis/compare_runs.py" "$MAX_CODE_BYTES"
print_code "Summarize results" "$ROOT_DIR/analysis/summarize_results.py" "$MAX_CODE_BYTES"

if (( FULL == 1 )); then
  # Optional extras
  print_code "Pull results" "$ROOT_DIR/deploy/pull_results.sh" "$MAX_CODE_BYTES"
  print_code "QoS clear" "$ROOT_DIR/qos/clear.py" "$MAX_CODE_BYTES"
  print_code "Traffic utils" "$ROOT_DIR/traffic/utils.py" "$MAX_CODE_BYTES"
fi

# Optional: latest run metadata (safe, small)
if (( RUNS_N > 0 )); then
  section "RECENT RUN METADATA (newest ${RUNS_N})"
  echo '```'
  runs_dir="$ROOT_DIR/results"
  if [[ -d "$runs_dir" ]]; then
    mapfile -t newest < <(ls -1dt "$runs_dir"/* 2>/dev/null | head -n "$RUNS_N" || true)
    for r in "${newest[@]}"; do
      if [[ -f "$r/metadata.json" ]]; then
        echo
        echo "# $(basename "$r")"
        clip_file "$r/metadata.json" "$MAX_JSON_BYTES"
      else
        echo
        echo "# $(basename "$r") (no metadata.json)"
      fi
    done
  else
    echo "No results/ directory found"
  fi
  echo '```'
fi

# Optional: tail logs (can be large—guarded by --logs)
if (( LOG_TAIL > 0 )); then
  section "RECENT LOG TAILS (tail=${LOG_TAIL})"
  echo '```'
  runs_dir="$ROOT_DIR/results"
  mapfile -t newest < <(ls -1dt "$runs_dir"/* 2>/dev/null | head -n 1 || true)
  if [[ ${#newest[@]} -gt 0 ]]; then
    r="${newest[0]}"
    echo "# run: $(basename "$r")"
    for f in "$r"/host*_logs/*.jsonl "$r"/host*_logs/*.stdout; do
      [[ -f "$f" ]] || continue
      echo
      echo "## $f"
      tail -n "$LOG_TAIL" "$f" 2>/dev/null || true
    done
  else
    echo "No runs found."
  fi
  echo '```'
fi

section "END"
echo "If you need less context: re-run with fewer docs or lower MAX_*_BYTES."
