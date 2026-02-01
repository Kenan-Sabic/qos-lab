Project Summary

This repository is a research-oriented QoS experiment harness for a GNS3-based network lab.
It supports repeatable experiments comparing baseline shaping vs QoS policies, structured data collection, and offline analysis.

The long-term goal is to evolve this system into a closed-loop adaptive QoS controller that:

forecasts traffic demand,

generates tc policies dynamically,

and evaluates performance under irregular and bursty traffic patterns.

This is both an implementation platform and a research testbed.

Lab Topology (current)

Management network: 192.168.200.0/24

Devices:

dist1, dist2 → Linux routers (tc shaping on eth2)

core1 -> core router between dist1 and dist2, just does forwarding

host1 → traffic sender

host2 → traffic receiver

Traffic bottleneck interface: eth2 on routers
Traffic is UDP-based with DSCP marking and HTB + fq_codel scheduling.

Key Directories
deploy/     → automation (run_experiment.sh, push scripts)
traffic/    → sender & receiver (UDP traffic generator)
qos/        → tc policy application (apply.py, baseline_htb.py, policy.json)
analysis/   → result parsing & comparison tools
inventory/  → device definitions
docs/       → project documentation
results/    → experiment outputs (gitignored)
runs/       → run index (CSV)
tools/      → context & helper scripts

How to Run an Experiment

Baseline:

MODE=baseline bash deploy/run_experiment.sh traffic/scenarios/scenario2.json

Run naming is automatic:

YYYYMMDD_HHMMSS__mode__scenario__linkRATE__gitcommit__label

Each run produces:

results/<run_id>/
├── metadata.json
├── scenario.json
├── dist*_qos_eth2.json
├── host1_logs/sender.jsonl
└── host2_logs/receiver.jsonl


Traffic Model

Protocol: UDP

Custom packet format with timestamp + sequence number

Classes: voip, video, be, bulk

Scenario-driven via JSON:

constant rate

rate schedules

microbursts

jitter and VBR

bounded catch-up mode

Rationale for UDP:

deterministic load generation

avoids TCP congestion control masking QoS behavior

supports precise one-way delay measurement

Analysis Tools

Per-run summary:

python3 analysis/analyze_run.py results/<run_id>/

Compare runs:

python3 analysis/compare_runs.py results/<baseline_run>/ results/<qos_run>/

Metrics:

throughput (payload + wire estimate)

loss %

jitter

one-way delay (NTP-synchronized)

per-class aggregation

CSV export supported.

Source of Truth Files

inventory/devices.json → devices

qos/policy.json → QoS policy

deploy/run_experiment.sh → orchestration

traffic/run.py & receiver.py → data plane

analysis/*.py → metrics

docs/*.md → conceptual design

Research Direction (Controller)

Planned controller will:

ingest time-series metrics

forecast per-class demand (ARIMA, EWMA, LSTM, regression, heuristics)

optimize class bandwidth allocation (constraints: link_mbit, priorities)

generate tc policy dynamically

validate improvement vs static policy

Key research questions:

Can forecasting reduce loss and jitter under bursts?

Which model performs best under irregular traffic?

How fast can adaptation occur without instability?

Rules for LLM Assistance

When helping with this project:

Prefer small, explicit diffs

Do not refactor unrelated files

Do not introduce agentic automation

Keep scripts readable and reproducible

Assume Linux + Python 3.10+

Avoid external dependencies unless justified

Treat this as a research system, not just an app
