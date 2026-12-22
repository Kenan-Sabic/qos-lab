#!/usr/bin/env python3
import argparse
from pathlib import Path

from controller.config import ControllerConfig
from controller.inventory import resolve_devices_and_policy
from controller.app import ControllerApp


def build_argparser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="QoS closed-loop controller (online, SSH-polled).")

    # Required experiment context
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--inventory", required=True, help="Path to inventory/devices.json")
    ap.add_argument("--policy", required=True, help="Path to qos/policy.json")

    # Tags
    ap.add_argument("--bottleneck-tag", default="bottleneck")
    ap.add_argument("--receiver-tag", default="receiver")

    # Timing
    ap.add_argument("--poll-interval", type=float, default=1.0)
    ap.add_argument("--control-interval", type=float, default=5.0)
    ap.add_argument("--min-hold", type=float, default=10.0)

    # EWMA
    ap.add_argument("--ewma-alpha", type=float, default=0.3)

    # Thresholds (V1 heuristic)
    ap.add_argument("--loss-thresh", type=float, default=0.5)
    ap.add_argument("--voip-owd-thresh", type=float, default=20.0)
    ap.add_argument("--tc-drop-thresh", type=int, default=10)

    # Safety
    ap.add_argument("--max-step-frac", type=float, default=0.15)
    ap.add_argument("--voip-min-floor", type=int, default=5)

    # SSH
    ap.add_argument(
        "--ssh-key",
        default="",
        help="SSH private key path (optional). If empty, use default ssh behavior/agent."
    )
    ap.add_argument(
        "--ssh-arg",
        action="append",
        default=[],
        help="Extra ssh argv item (repeatable). If the value starts with '-', use --ssh-arg=<value>. "
             "Example: --ssh-arg=-F --ssh-arg=./ssh_config"
    )
    ap.add_argument(
        "--ssh-opt",
        action="append",
        default=[],
        help="Extra ssh -o option (repeatable), pass as Key=Value. "
             "Example: --ssh-opt StrictHostKeyChecking=accept-new"
    )

    ap.add_argument("--strategy", default="threshold_ewma_v1", help="Controller strategy name (e.g., threshold_v1).")
    ap.add_argument("--apply", action="store_true", help="Actually apply policy changes (default: dry-run).")


    # Runtime control
    ap.add_argument("--stop-file", default="", help="If set, controller exits when this file exists.")

    return ap


def main() -> int:
    args = build_argparser().parse_args()

    results_dir = Path(args.results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)

    # ---- Build ssh args (argv tokens, no parsing) ----
    # Always include options that prevent hangs and improve robustness.
    # Users can override by adding their own --ssh-opt values later.
    default_ssh_opts = [
        "BatchMode=yes",
        "StrictHostKeyChecking=accept-new",
        "ServerAliveInterval=15",
        "ServerAliveCountMax=3",
    ]

    ssh_args = []
    # Raw argv tokens first
    ssh_args.extend(args.ssh_arg)

    # Then -o options
    # Add defaults first, then user-provided options (user options later in argv usually override earlier ones).
    for opt in default_ssh_opts:
        ssh_args.append(f"-o{opt}")
    for opt in args.ssh_opt:
        ssh_args.append(f"-o{opt}")

    cfg = ControllerConfig(
        # Experiment context
        run_id=args.run_id,
        results_dir=str(results_dir),
        inventory_path=args.inventory,
        policy_path=args.policy,

        # Tags
        bottleneck_tag=args.bottleneck_tag,
        receiver_tag=args.receiver_tag,

        # Timing
        poll_interval_s=args.poll_interval,
        control_interval_s=args.control_interval,
        min_hold_s=args.min_hold,

        # EWMA
        ewma_alpha=args.ewma_alpha,

        # Thresholds
        loss_threshold_pct=args.loss_thresh,
        voip_owd_threshold_ms=args.voip_owd_thresh,
        tc_drop_threshold=args.tc_drop_thresh,

        # Safety
        max_step_frac=args.max_step_frac,
        voip_min_floor_mbit=args.voip_min_floor,

        # SSH
        ssh_key_path=(args.ssh_key or None),
        ssh_args=ssh_args,

        # Strategy / actuation
        strategy_name=args.strategy,
        apply_enabled=args.apply,

        # Runtime control
        stop_file=(args.stop_file or None),
    )

    # Resolve bottleneck device + receiver device + iface + link_mbit
    cfg = resolve_devices_and_policy(cfg)

    app = ControllerApp(cfg)
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
