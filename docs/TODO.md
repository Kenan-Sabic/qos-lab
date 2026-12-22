# TODO

Open items that are known but deferred. Remove an item when it is done (note it in `decisions.md` / TESTBED change log if it affects results).

## Before runs count as valid results

- [ ] `deploy/run_experiment.sh`: record in `metadata.json`
  - controller settings: strategy, `--poll-interval`, `--control-interval`, `--min-hold`, thresholds, EWMA alpha (RQ3 variable; today they exist only as defaults in `controller/main.py` / `config.py`)
  - `chronyc -n tracking` from sender and receiver
  - `tc qdisc show` on all routers before the run
  - GNS3 snapshot name
  - host CPU governor and boost state
- [ ] Run validity check: flag a run invalid if receiver `owd_neg_samples > 0` or PC chrony offset is above a set threshold.
- [ ] CPU governor: one fixed setting for all valid runs (e.g. `performance`, boost decided once), set by a pre-run step so it cannot be forgotten; restore `powersave` afterwards.
- [ ] Repetitions: N runs per configuration, randomised (or interleaved) run order, seeds recorded.
- [ ] `--apply` flag: on `threshold_controller_v1`, `controller/config.py` has `apply_enabled = True` and `--apply` is never read, so a dry run is impossible from the CLI. Wire the flag to the config.
- [ ] Decide whether core1 is QoS-monitored only (tag `core`) or also gets a policy; `run_experiment.sh` applies policy to every device tagged `dist`.

## Testbed

- [ ] Throughput ceiling: TCP single stream host1 -> host2, no policy, 30 s = 289/288 Mbit/s, 477 retransmits (2026-12-22). Repeat with `-P 4`, UDP (`-u -b 400M`) and reverse (`-R`); record in TESTBED.md section 8.
