# QoS Lab – Experiment Harness

This repository contains a reproducible experiment harness for evaluating QoS policies in a GNS3-based network lab.
It supports baseline shaping, HTB-based QoS, automated deployment, structured result collection, and analysis tooling.

The goal is to provide a clean foundation for:

- Comparing baseline vs QoS behavior

- Running repeatable traffic scenarios

- Collecting structured metrics

- Preparing for adaptive / controller-driven QoS later

## Lab Assumptions

Topology assumptions (current):

- Management network: 192.168.200.0/24

Devices:

- dist1, dist2 – routers

- host1 – traffic sender

- host2 – traffic receiver

- Bottleneck interface on routers: eth2

- Routers run Linux tc

- Hosts run Alpine Linux with doas enabled

## Repository Structure
```
analysis/     # result parsing & comparison
deploy/       # automation scripts
inventory/    # device inventory
qos/           # traffic control logic
traffic/       # sender & receiver
results/       # generated experiment outputs (gitignored)
runs/          # run index (csv/jsonl)
```
## Inventory

inventory/devices.json defines all devices:
```
{
  "devices": [
    {
      "name": "dist1",
      "role": "router",
      "user": "root",
      "ip": "192.168.200.21",
      "dest": "/root/testbed/qos",
      "push": "qos",
      "tags": ["dist"]
    }
  ]
}
```
Tags used:

- dist → routers

- sender → traffic source

- receiver → traffic sink

## Running Experiments
Baseline (HTB cap only)
```
MODE=baseline bash deploy/run_experiment.sh \
  traffic/scenarios/scenario2.json
```

QoS (HTB + class shaping)
```
MODE=qos bash deploy/run_experiment.sh \
  traffic/scenarios/scenario2.json
```

With label & notes
```
MODE=qos bash deploy/run_experiment.sh \
  traffic/scenarios/scenario2.json \
  bulk_overload \
  "qos enabled, heavy bulk traffic"
```
## Run Naming Scheme

Runs are auto-named:
```
YYYYMMDD_HHMMSS__mode__scenario__linkRATE__gitcommit__label
```

Example:
```
20260114_213010__baseline__scenario2__link200__13bcd4d
```
## Output Structure

Each run produces:
```
results/<run_id>/
├── metadata.json
├── scenario.json
├── dist1_qos_eth2.json
├── host1_logs/
│   └── sender.jsonl
└── host2_logs/
    ├── receiver.jsonl
    └── receiver.stdout
```
Metadata Example
```
{
  "run_id": "...",
  "timestamp": "...",
  "mode": "baseline",
  "scenario_rel": "...",
  "git_commit": "13bcd4d",
  "git_dirty": true,
  "inventory_file": "inventory/devices.json",
  "notes": "...",
  "sender": {...},
  "receiver": {...}
}
```
## Analysis
Per-run summary
```
python3 analysis/analyze_run.py results/<run_id>/
```
Compare baseline vs QoS
```
python3 analysis/compare_runs.py \
  results/<baseline_run>/ \
  results/<qos_run>/
```

Outputs:

- throughput (Mbps)

- loss %

- jitter

- deltas between modes

## Traffic Scenarios

See docs/TRAFFIC_MODEL.md for details on traffic generation and protocol design.

Scenarios live in:
```
traffic/scenarios/*.json
```

Example:
```
{
  "flows": [
    {
      "class": "bulk",
      "rate_bps": 300000000
    }
  ]
}
```

Classes supported:

- voip

- video

- be

- bulk

## QoS Implementation

QoS uses:

- HTB root qdisc

- fq_codel per class

- DSCP classification

- policy defined in:
```
qos/policy.json
```

Baseline mode:

- HTB single class (cap only)

- Same scheduler family (fair comparison)

## Deployment

Push code to all devices:
```
bash deploy/push_all.sh
```

Runner handles:

- deployment

- applying policy

- starting receiver

- running sender

- collecting stats

- pulling logs

## Run Index

Every run is appended to:
```
runs/runs.csv
```

Fields:

- run_id

- timestamp

- mode

- commit

- dirty

- scenario

- notes

## Current State

Stable:

- baseline vs QoS runner

- auto naming

- structured outputs

- analysis scripts

Planned:

- CSV exports

- batch summaries

- adaptive controller

- irregular traffic patterns

## Notes

This repo intentionally separates:

- control plane (deploy, inventory)

- data plane (traffic, tc)

- analysis (post-processing)

This makes it easy to evolve toward:

- closed-loop control

- real-time policy adjustment

- research-grade evaluation
