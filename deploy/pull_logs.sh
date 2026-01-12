#!/usr/bin/env bash
set -eu
RUN_ID="${1:-run_$(date +%Y%m%d_%H%M%S)}"
mkdir -p "../results/$RUN_ID"

# receiver host
rsync -av "alpine@192.168.200.32:~/testbed/traffic/logs/" "../results/$RUN_ID/receiver_logs/"

# sender host
rsync -av "alpine@192.168.200.31:~/testbed/traffic/logs/" "../results/$RUN_ID/sender_logs/"

# dist router qos stats snapshot
ssh root@192.168.200.21 "~/testbed/qos/show.py --iface eth2" > "../results/$RUN_ID/dist1_qos.json"
ssh root@192.168.200.22 "~/testbed/qos/show.py --iface eth2" > "../results/$RUN_ID/dist2_qos.json"
