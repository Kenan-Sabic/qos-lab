# controller/config.py

from dataclasses import dataclass, field
from typing import Optional, List


@dataclass
class TargetDevice:
    """Resolved device from inventory."""
    name: str
    user: str
    ip: str
    dest: str
    tags: List[str]
    qos_iface: str


@dataclass
class ControllerConfig:
    # ---- Experiment context ----
    run_id: str
    results_dir: str

    inventory_path: str
    policy_path: str

    # ---- Device selection ----
    bottleneck_tag: str = "bottleneck"
    receiver_tag: str = "receiver"

    bottleneck_device: Optional[TargetDevice] = None
    receiver_device: Optional[TargetDevice] = None

    # ---- Network / policy parameters ----
    iface: Optional[str] = None          # resolved QoS interface (egress)
    link_mbit: Optional[int] = None      # from policy.json

    # ---- Timing ----
    poll_interval_s: float = 1.0         # receiver + tc polling cadence
    control_interval_s: float = 5.0      # how often to recompute/apply policy
    min_hold_s: float = 10.0             # minimum time between policy changes

    # ---- EWMA / state ----
    ewma_alpha: float = 0.3


    #---- Strategy thresholds (V1 heuristic) ----
    loss_threshold_pct: float = 0.5
    voip_owd_threshold_ms: float = 20.0
    tc_drop_threshold: int = 10

    # NEW: bulk-only threshold + tc corroboration + debounce
    bulk_loss_threshold_pct: float = 2.0        # bulk-only trigger, percent-points
    tc_overlimit_threshold: int = 2000          # HTB congestion proxy per poll
    trigger_consecutive: int = 2                # require N consecutive bad decisions

    # ---- Safety constraints ----
    max_step_frac: float = 0.15          # max ±15% change per apply
    voip_min_floor_mbit: int = 5         # never go below this
    bulk_max_cap_mbit: Optional[int] = None

    # ---- Rollback / stability ----
    rollback_on_apply_failure: bool = True
    rollback_on_perf_regression: bool = False
    regression_loss_pct: float = 2.0     # example rollback trigger
    regression_owd_ms: float = 50.0

    # ---- SSH behavior ----
    ssh_key_path: Optional[str] = None
    ssh_args: List[str] = field(default_factory=list)

    # ---- Logging ----
    controller_log_name: str = "controller.jsonl"
    log_inputs: bool = True
    log_decisions: bool = True
    log_policies: bool = True

    # ---- Strategy selection ----
    strategy_name: str = "threshold_v1"

    # ---- Runtime control ----
    stop_file: Optional[str] = None  # e.g. results/<run_id>/STOP to exit cleanly


    # ---- Apply behavior ----
    apply_enabled: bool = False  # dry-run by default; main.py sets it from --apply
