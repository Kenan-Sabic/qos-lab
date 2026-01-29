# Dataset Schema

This document defines the structure and semantics of all data produced by QoS Lab experiments, including sender logs, receiver logs, QoS snapshots, and derived summaries.

All datasets are stored per run under:

```
results/<run_id>/
```


---

## Directory Layout

```
results/<run_id>/
├── metadata.json
├── scenario.json
├── dist1_qos_eth2.json
├── host1_logs/
│ └── sender.jsonl
└── host2_logs/
├── receiver.jsonl
└── receiver.stdout
```


---

## 1. metadata.json

Describes experiment provenance and configuration.

Fields:

| Field | Type | Description |
|------|------|-------------|
| run_id | string | Unique run identifier |
| timestamp | ISO string | Start time of experiment |
| mode | string | baseline / qos / controller |
| scenario_rel | string | Path to scenario file |
| git_commit | string | Git commit hash |
| git_dirty | bool | Uncommitted changes flag |
| inventory_file | string | Device inventory used |
| notes | string | Optional notes |
| sender | object | Sender device info |
| receiver | object | Receiver device info |

---

## 2. scenario.json

Copy of the scenario used for this run.

Defines flows, rates, bursts, jitter, schedules, and timing.

---

## 3. sender.jsonl (host1_logs)

JSON Lines file with sender-side statistics.

Record types:

### sender_stats
Emitted periodically per flow.

```json
{
  "ts": 1768573126.5,
  "type": "sender_stats",
  "flow_id": 3,
  "class": "bulk",
  "send_pps_est": 25000.3,
  "send_bps_est": 140000000.0
}
```
flow_done

Final record per flow.
```
{
  "ts": 1768573200.1,
  "type": "flow_done",
  "flow_id": 3,
  "class": "bulk",
  "sent_pkts": 450000,
  "sent_bytes_est": 630000000
}
```


## receiver.jsonl (host2_logs)
Main measurement dataset.

Record types:
### periodic
Emitted every report interval per flow.
```
{
  "ts": 1768573126.519,
  "type": "periodic",
  "flow_id": 3,
  "class": "bulk",
  "pkts": 262605,
  "bytes": 367647000,
  "duration_s": 29.99,
  "payload_bps": 98041318.54,
  "wire_bps_est": 98181377.57,
  "lost_pkts_est": 0,
  "loss_pct_est": 0.0,
  "jitter_s_est": 0.000116,
  "first_ts": 1768573093.76,
  "last_ts": 1768573123.75,
  "max_seq_seen": -1,
  "reordered_pkts": 0,
  "owd_avg_ms": 1.197,
  "owd_min_ms": 0.44,
  "owd_max_ms": 6.03,
  "owd_std_ms": 0.375,
  "owd_samples": 262605,
  "owd_neg_samples": 0,
  "owd_p50_ms": 1.194,
  "owd_p95_ms": 1.705,
  "owd_p99_ms": 2.136
}
```
### final 
Final snapshot at termination.

Same schema as periodic with "type": "final".

## 5. dist*_qos_ethX.json
Snapshot of Linux tc class statistics.
```
{
  "iface": "eth2",
  "mode": "qos",
  "classes": {
    "bulk": {
      "classid": "1:40",
      "bytes": 616082964,
      "pkts": 427242,
      "dropped": 4076,
      "overlimits": 232503
    }
  }
}
```

## Derived Metrics (analysis tools)
Computed by analysis/analyze_run.py and compare_runs.py:

Per class:

- flows

- payload_mbps

- wire_mbps

- loss_pct

- lost_pkts

- jitter_ms

- owd_avg_ms

- owd_std_ms

- owd_p50_ms

- owd_p95_ms

- owd_p99_ms

- owd_samples

- owd_neg_samples

## CSV Export Schema
Generated via:
```
python3 analyze_run.py <run_dir> --csv-out summary.csv
```
Columns:
```
class,flows,payload_mbps,wire_mbps,loss_pct,lost_pkts,jitter_ms,
owd_avg_ms,owd_std_ms,owd_p50_ms,owd_p95_ms,owd_p99_ms,
owd_samples,owd_neg_samples
```

## Research Usage
This dataset enables:

- time-series analysis

- per-class QoS comparison

- controller feedback loops

- ML forecasting

- policy optimization studies

All records are timestamped and reproducible.
