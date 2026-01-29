# Analysis

This directory contains scripts for post-processing and summarizing experiment results.
The goal is to transform raw receiver logs into comparable metrics for research evaluation.

---

## Input Data

Each run produces:
- sender.jsonl (sender-side statistics)
- receiver.jsonl (per-flow metrics)
- metadata.json (run description)

Receiver logs include:
- throughput (payload_bps, wire_bps_est)
- packet loss
- jitter (RFC3550 estimator)
- one-way delay (requires NTP sync)
- reordering statistics

---

## analyze_run.py

Purpose:
- Summarize a single experiment run

Features:
- Loads final or latest periodic per-flow records
- Aggregates metrics by traffic class
- Outputs:
  - throughput (Mbps)
  - loss percentage
  - jitter (ms)
  - one-way delay statistics
  - flow counts

Supports:
- Console summary
- JSON output
- CSV export

CSV fields:
- class
- flows
- payload_mbps
- wire_mbps
- loss_pct
- jitter_ms
- owd_avg_ms
- owd_std_ms
- owd_p50_ms / p95 / p99
- owd_samples
- owd_neg_samples

---

## compare_runs.py

Purpose:
- Compare two runs (baseline vs QoS)

Features:
- Per-class delta computation
- Highlights:
  - throughput changes
  - loss reduction/increase
  - jitter differences
  - delay improvements

Used for:
- Quantitative QoS evaluation
- Plotting and reporting

---

## summarize_results.py

Purpose:
- Batch processing of multiple runs
- Generate tables across experiments

---

## Planned Extensions

- Time-series visualization
- Controller performance evaluation
- Forecasting accuracy metrics
- Confidence intervals
- CSV → plotting pipeline (matplotlib / pandas)

---

## Research Role

The analysis layer provides:
- Objective performance comparison
- Evidence for controller effectiveness
- Dataset for algorithm evaluation
- Input to forecasting models
