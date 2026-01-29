# Roadmap

This project evolves from a static QoS experiment harness into a research platform
for adaptive and predictive traffic control in a controlled lab environment.

The roadmap is structured in research-driven phases.

---

## Phase 1: Baseline QoS Evaluation (Completed)

Goals:
- Build reproducible experiment harness
- Compare baseline shaping vs QoS policies
- Collect structured metrics

Implemented:
- Scenario-driven traffic generation
- Automated deployment and log collection
- Per-class metrics (throughput, loss, jitter, one-way delay)
- Analysis and comparison scripts

Outcome:
- Stable experimental platform
- Verified correctness of traffic classification and shaping

---

## Phase 2: Complex Traffic Scenarios (In Progress)

Goals:
- Model realistic and irregular traffic patterns
- Stress QoS mechanisms under dynamic load

Planned features:
- Microbursts
- Rate schedules
- Variable bit rate (VBR)
- Multi-flow interference
- Long-running scenarios

Research questions:
- How do different QoS policies behave under bursty traffic?
- Which classes degrade first under congestion?

---

## Phase 3: Controller Prototype (Planned)

Goals:
- Introduce a control loop that modifies QoS policy during runtime

Features:
- Periodic metric collection
- Policy.json regeneration
- Live tc reconfiguration

Controller inputs:
- Throughput
- Loss
- Delay
- Queue depth (optional)

Controller outputs:
- Adjusted class min/ceil rates
- Priority rebalancing

---

## Phase 4: Forecasting Algorithms (Research Core)

Algorithms to evaluate:
- Moving average / EWMA
- ARIMA time-series prediction
- Threshold-based heuristics
- PID-style control
- (Optional) Reinforcement learning

Metrics for evaluation:
- Stability
- Convergence speed
- Fairness
- QoS violations

Research questions:
- Can future congestion be predicted from traffic history?
- Which algorithms best maintain QoS guarantees?

---

## Phase 5: Evaluation & Thesis Results

Goals:
- Compare static QoS vs adaptive QoS
- Quantify benefits of prediction
- Produce reproducible datasets
- Generate figures and tables for thesis

Deliverables:
- Dataset of runs
- CSV summaries
- Graphs
- Final analysis scripts
