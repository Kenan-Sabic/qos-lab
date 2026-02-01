#!/usr/bin/env bash
# Generate a pasteable LLM context bundle for qos-lab

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

DOCS=(
  docs/LLM_START_HERE.md
  docs/PROJECT_OVERVIEW.md
  docs/ROADMAP.md
  docs/TRAFFIC_MODEL.md
  docs/DATASET_SCHEMA.md
  docs/CONTROLLER_API.md
)

CORE_FILES=(
  deploy/run_experiment.sh
  qos/policy.json
  traffic/run.py
  traffic/receiver.py
  analysis/analyze_run.py
)

echo "=============================="
echo "QoS Lab – LLM Context Bundle"
echo "=============================="
echo
echo "Project root: $ROOT"
echo "Generated: $(date -Iseconds)"
echo
echo "Instructions:"
echo "This is project context for an assistant. Do not rewrite entire project."
echo "Focus only on requested files or changes."
echo
echo "------------------------------"
echo "DOCUMENTATION"
echo "------------------------------"
echo

for f in "${DOCS[@]}"; do
  if [[ -f "$ROOT/$f" ]]; then
    echo "### FILE: $f"
    echo '```'
    sed 's/^/    /' "$ROOT/$f"
    echo '```'
    echo
  fi
done

echo "------------------------------"
echo "CORE SOURCE FILES"
echo "------------------------------"
echo

for f in "${CORE_FILES[@]}"; do
  if [[ -f "$ROOT/$f" ]]; then
    echo "### FILE: $f"
    echo '```python'
    sed 's/^/    /' "$ROOT/$f"
    echo '```'
    echo
  fi
done

echo "------------------------------"
echo "END OF CONTEXT"
echo "------------------------------"
