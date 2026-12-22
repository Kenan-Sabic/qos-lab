# 📊 QoS Controller Metrics Reference

## Purpose

This document defines:

1. Metrics currently used by the controller (operational metrics)  
2. Derived metrics used for decisions  
3. Candidate research metrics (future optimization targets)  
4. Measurement locations and interpretation guidance  

This document serves as a **single reference source** for understanding what each metric represents and how it is used.

---

# ✅ Currently Used Controller Metrics

## Traffic Presence

| Metric | Description | Source | Used For |
|---|---|---|---|
voip_present | Whether VoIP traffic is detected | Receiver / classifier | Strategy selection |
bulk_present | Whether bulk traffic is detected | Receiver / classifier | Strategy selection |

---

## Loss Metrics

| Metric | Description | Source | Used For |
|---|---|---|---|
voip_loss_pct | VoIP packet loss percentage | Receiver stats | VoIP protection trigger |
bulk_loss_pct | Bulk packet loss percentage | Receiver stats | Congestion detection |
loss_threshold_pct | Loss threshold when VoIP present | Config | Decision boundary |
bulk_loss_threshold_pct | Loss threshold when only bulk exists | Config | Bulk-only decision boundary |

---

## Delay Metrics

| Metric | Description | Source | Used For |
|---|---|---|---|
voip_owd_p95_ms | VoIP one-way delay (95th percentile) | Receiver timestamp analysis | Latency protection |
voip_owd_threshold_ms | Allowed VoIP delay threshold | Config | Decision trigger |

---

## Queue / Congestion Proxy Metrics

| Metric | Description | Source | Used For |
|---|---|---|---|
bulk_tc_drop | Packets dropped by TC | Router TC stats | Congestion detection |
bulk_tc_overlimits | HTB overlimit events | Router TC stats | Congestion proxy |
tc_drop_threshold | Drop threshold | Config | Decision trigger |
tc_overlimit_threshold | Overlimit threshold | Config | Decision trigger |

---

## Utilization Metrics

| Metric | Description | Source | Used For |
|---|---|---|---|
bulk_thr_bps | Bulk throughput estimate | Receiver EWMA | Utilization estimation |
bulk_util | Bulk throughput / link capacity | Derived | Congestion inference |

---

## Control Stability Metrics

| Metric | Description | Source | Used For |
|---|---|---|---|
trigger_consecutive | Required bad cycles before action | Config | Debounce |
voip_bad_streak | Consecutive VoIP bad cycles | Controller state | Action gating |
bulk_bad_streak | Consecutive Bulk bad cycles | Controller state | Action gating |
min_hold_s | Minimum time between actions | Config | Stability |

---

# 📐 Derived Logical Signals

## Congestion Detection

### Bulk Only

```bulk_loss_bad OR bulk_drop_bad OR bulk_overlimit_with_high_util
```


### VoIP Present
```
voip_loss_bad OR voip_delay_bad OR congestion_proxy
```
---

# 🧪 Research Candidate Metrics (Future Objectives)

## User Experience Metrics

| Metric | Represents | Measurement Location |
|---|---|---|
VoIP MOS estimate | Perceived call quality | Derived from loss + delay + jitter |
P95 latency | Tail latency experience | Receiver timestamps |
Jitter variance | Media smoothness | Receiver timestamps |

---

## Network Efficiency Metrics

| Metric | Represents | Measurement Location |
|---|---|---|
Link utilization | Resource usage efficiency | Router + receiver |
Goodput ratio | Useful data vs total | Sender + receiver |
Fairness index (Jain) | Multi-flow fairness | Receiver |

---

## Stability Metrics

| Metric | Represents | Measurement Location |
|---|---|---|
Policy oscillation rate | Controller stability | Controller logs |
Mean time between actions | Control calmness | Controller logs |
Queue variance | Buffer stability | Router TC stats |

---

## Congestion Quality Metrics

| Metric | Represents | Measurement Location |
|---|---|---|
AQM drop rate | Controlled congestion behavior | TC fq_codel stats |
ECN mark rate | Early congestion signaling | TC + packet capture |
Queue delay (sojourn time) | Real congestion level | fq_codel stats |

---

## System Performance Metrics

| Metric | Represents | Measurement Location |
|---|---|---|
Controller reaction latency | Automation responsiveness | Controller timestamps |
Telemetry delay | Data freshness | End-to-end logs |
Decision accuracy | Correct action ratio | Offline analysis |

---

# 🧱 Lab-Specific Reality Metrics (Important for Research Context)

These help explain experimental constraints.

| Metric | Why Important |
|---|---|
Virtual drop baseline | Expected AQM behavior in VM lab |
Host UDP buffer errors | Host limitation vs network issue |
Scheduler jitter | VM timing precision limits |
Timer resolution limit | Traffic generator ceiling |

---

# 🎯 Primary Research Goal Metrics (Shortlist)

## Tier 1 (Must Have)

- VoIP loss %
- VoIP P95 latency
- Link utilization %
- Bulk goodput %

---

## Tier 2 (Good to have)

- Policy oscillation frequency
- Jain fairness index
- AQM drop stability

---

## Tier 3 (Advanced / Future)

- MOS estimation (overall quality of experience)
- ECN response behavior  (Currently bits are unused due to assumption that they are rarely used in real networks despite attempts to normalize)
- Queue sojourn distribution (queue specific metric for average queue waiting times)

---

# ⚠️ Interpretation Notes

## fq_codel Drops
Expected near link saturation.  
Not necessarily failure — often indicates correct AQM behavior.

---

## UDP Loss in Virtual Lab
May be influenced by:
- VM scheduling
- Host buffer limits
- Timer precision
- Softirq backlog

---

## Overlimits in HTB
Usually indicates:
- Class attempting to exceed configured rate  
Not automatically congestion failure.

---

# 📎 Measurement Locations Summary

| Layer | Tools |
|---|---|
Host Sender | sender logs, pps estimator |
Host Receiver | receiver logs, nstat, iperf |
Router TC | tc -s qdisc, tc -s class |
Kernel Network | nstat, ss |
Controller | decision logs |

---

# 📌 Current Lab Baseline Assumptions

- Link nominal: 200 Mbps  
- Stable effective: ~190 Mbps  
- fq_codel used for AQM realism  
- Host UDP buffers increased  
- txqueuelen increased  
- AQM drops accepted as normal behavior  

---

# 🔮 Future Expansion Areas

Potential advanced research directions:

- Multi-objective QoS optimization  
- Predictive congestion control (trend detection)  
- Intent-driven QoS automation  
- ML-assisted traffic classification  
- Confidence-aware control decisions  
