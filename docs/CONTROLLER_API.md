---

# 📄 `docs/CONTROLLER_API.md`

```md
# Controller API Specification

This document defines the interface between the adaptive controller and the QoS policy system.

The controller is responsible for dynamically generating QoS configurations based on observed traffic and performance metrics.

---

## Design Goals

The controller must:

- observe network metrics
- predict future traffic or congestion
- compute new QoS policies
- apply them safely to routers
- operate in closed-loop control

---

## Inputs to Controller

### 1. Receiver Metrics

From receiver.jsonl or CSV summaries:

- throughput per class
- loss rate
- jitter
- one-way delay
- burst indicators
- queue behavior

### 2. TC Statistics

From dist*_qos_ethX.json:

- dropped packets
- overlimits
- bytes per class

### 3. Scenario Metadata

From metadata.json:

- scenario
- mode
- run history
- topology

---

## Controller Output: policy.json

The controller produces a policy file compatible with `qos/apply.py`.

Example:

```json
{
  "iface": "eth2",
  "link_mbit": 200,
  "classes": {
    "voip":  { "min_mbit": 20, "ceil_mbit": 200, "prio": 0, "dscp": "ef" },
    "video": { "min_mbit": 60, "ceil_mbit": 200, "prio": 1, "dscp": "af41" },
    "be":    { "min_mbit": 40, "ceil_mbit": 200, "prio": 2, "dscp": "cs0" },
    "bulk":  { "min_mbit": 5,  "ceil_mbit": 200, "prio": 3, "dscp": "cs1" }
  }
}
```

## Algorithm Classes

Planned controller algorithms:

### 1. Heuristic Rules

- if loss > threshold → increase min_mbit

- if delay > threshold → raise priority

- if bulk dominates → cap bulk class

### 2. Forecasting Models
- moving averages

- exponential smoothing

- ARIMA

- Holt-Winters

- LSTM (future)

Inputs:

- throughput time series

- burst frequency

- delay trends

Outputs:

- predicted load per class

### 3. Optimization Models

Solve constrained optimization:

Objective:

- minimize delay for VoIP/video

- minimize loss

- maximize fairness

Constraints:

- sum(min_mbit) ≤ link_mbit

- priorities preserved

- stability limits

### Safety Constraints

Controller must enforce:

- link capacity constraints

- minimum guaranteed bandwidth

- bounded policy changes

- rollback on failure

### Logging

Controller must log:

- input metrics

- predicted values

- chosen policy

- timestamps

- algorithm version

Format: JSONL

### Research Metrics

Controller performance evaluated by:

- QoS improvement vs baseline

- convergence speed

- stability

- oscillation behavior

- robustness to bursts

### Extensibility

The controller API allows:

- multiple algorithm modules

- pluggable forecasting backends

- comparison of control strategies

- repeatable experiments

### Long-Term Vision

The controller evolves into a:

- closed-loop network optimizer

- research testbed for adaptive QoS

- evaluation platform for ML-based traffic control
