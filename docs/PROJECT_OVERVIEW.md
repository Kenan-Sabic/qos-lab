# Project Overview

This project implements a reproducible experimental platform for studying Quality of Service (QoS) mechanisms and adaptive traffic control in a virtual network laboratory.

Unlike static QoS demonstrations, this system supports:
- repeatable traffic scenarios
- structured data collection
- automated deployment
- comparative analysis
- preparation for closed-loop control

The long-term research objective is to investigate whether predictive algorithms can improve QoS guarantees under dynamic and bursty traffic conditions.
Traffic is generated using a configurable UDP-based flow model (see TRAFFIC_MODEL.md).


---

## Motivation

Traditional QoS policies are manually configured and static.
Real networks experience:
- unpredictable traffic patterns
- microbursts
- competing flows
- temporal correlations

This project aims to answer:
- Can congestion be predicted before it happens?
- Can policies be adjusted automatically?
- Which algorithms perform best under realistic traffic?

---

## Scientific Contribution

This work provides:
1. A controlled experimental platform
2. A dataset of reproducible traffic experiments
3. A framework for testing forecasting algorithms
4. Quantitative evaluation of adaptive QoS

The novelty lies in integrating:
- traffic generation
- system control
- measurement
- prediction
into one unified experimental loop.

---

## Thesis Focus

Core research questions:
- How does static QoS compare to adaptive QoS?
- Can future congestion be inferred from recent history?
- What is the tradeoff between stability and responsiveness?
- Which classes benefit most from adaptation?

---

## Expected Outcomes

- A library of scenarios
- Multiple controller strategies
- Comparative metrics
- Graphs and tables for thesis
- Reproducible methodology
