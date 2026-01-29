#!/usr/bin/env bash
set -euo pipefail
echo "## TREE"
tree --filesfirst -L 3 . || true
echo
echo "## PROJECT"
sed -n '1,200p' docs/PROJECT.md || true
echo
echo "## TOPOLOGY"
sed -n '1,200p' docs/TOPOLOGY.md || true
echo
echo "## INVENTORY"
cat inventory/devices.json || true
echo
echo "## RUNNER"
sed -n '1,220p' deploy/run_experiment.sh || true
echo
echo "## QoS POLICY"
cat qos/policy.json || true
