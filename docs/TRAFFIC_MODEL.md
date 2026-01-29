# Traffic Generation Model

This document describes how traffic is generated in the QoS Lab platform, including protocol choice, flow structure, and traffic patterns.

---

## Protocol Choice: UDP

All traffic flows are generated using UDP.

### Rationale

UDP was chosen because:

- It provides full control over sending rate (no congestion control)
- It allows reproducible and deterministic traffic patterns
- It avoids interference from TCP algorithms (CUBIC, BBR, etc.)
- It exposes network behavior directly (loss, delay, jitter)
- It is commonly used for real-time traffic (VoIP, video, gaming)

TCP would adapt automatically and hide the effect of QoS policies, making controlled experimentation difficult.

This platform focuses on **network-level QoS**, not transport-level congestion control.

---

## Flow Model

Each traffic flow is defined by a `FlowConfig`:

- source host (host1)
- destination host (host2)
- UDP destination port (mapped to traffic class)
- payload size
- sending rate (pps or bps)
- duration
- start offset
- jitter
- burst specification (optional)
- rate schedule (optional)

Each flow is independent and runs in its own thread.

---

## Packet Format

Each UDP packet contains a small header:
(flow_id, sequence_number, send_timestamp_ns)

This enables the receiver to compute:

- packet loss
- reordering
- jitter
- one-way delay (with NTP sync)

Payload is padded to the configured payload size.

---

## Traffic Classes

Traffic classes are logical abstractions mapped to QoS classes:

- voip
- video
- be (best effort)
- bulk

Each class corresponds to:
- a UDP port
- a DSCP marking
- a QoS class in `tc`

This enables classification and per-class statistics.

---

## Rate Control Methods

Flows can be generated using different rate control methods:

### 1. Constant Bit Rate (CBR)
```"rate_bps": 100000000```


Packets are sent at a fixed rate.

---

### 2. Variable Bit Rate (VBR)

```"vbr": true```


Packet intervals are randomly varied ±20%.

Used to simulate video-like traffic.

---

### 3. Rate Schedules (Time-Varying)

```
"rate_schedule": [
{ "start_s": 0, "end_s": 10, "rate_bps": 50e6 },
{ "start_s": 10, "end_s": 20, "rate_bps": 150e6 }
]
```

Allows stepwise changes in traffic load over time.

---

### 4. Microbursts

```
"burst": {
"every_ms": 500,
"for_ms": 50,
"multiplier": 6.0
}
```


Traffic periodically spikes above baseline rate.

Models:
- buffer stress
- real-world aggregation bursts
- incast-like behavior

---

## Timing Model

- Time base: `time.monotonic()` for scheduling
- Send timestamps: `time.time_ns()` for OWD
- Bounded catch-up mode prevents runaway packet floods
- Optional jitter adds randomness to packet spacing

---

## Measurement Goals

Traffic is designed to evaluate:

- throughput per class
- loss rate
- jitter
- one-way delay
- behavior under congestion
- effect of QoS policies

---

## Limitations

- UDP traffic does not model TCP fairness
- No application-layer feedback
- No retransmissions
- No encryption overhead
- No flow termination signaling

These limitations are intentional to isolate network QoS behavior.

---

## Future Extensions

Planned extensions include:

- TCP traffic models
- mixed UDP/TCP scenarios
- trace-driven traffic
- replay of real traffic profiles
- adaptive traffic patterns driven by controller

---

## Research Value

This traffic model enables:

- controlled stress testing
- reproducible experiments
- evaluation of predictive algorithms
- study of microburst effects
- analysis of scheduling policies

It provides a synthetic but configurable approximation of real network workloads.

