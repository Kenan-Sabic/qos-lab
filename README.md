# Adaptive QoS Lab

Research testbed for adaptive QoS control loops using:
- FRR routers (tc/HTB/fq_codel)
- Scapy traffic generation
- Automated experiment runner
- Closed-loop policy control (future)

## Structure

- deploy/   → automation scripts
- qos/      → router enforcement scripts
- traffic/  → traffic generator & receiver
- inventory/→ device definitions
- results/  → experiment outputs (ignored by git)

## Usage

Push configs:
bash deploy/push_all.sh

Run experiment:
bash deploy/run_experiment.sh traffic/scenarios/scenario3.json exp01

## Author
Kenan Sabic
