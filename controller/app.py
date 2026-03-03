# controller/app.py
import os
import signal
import time
import json
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from controller.config import ControllerConfig
from controller.logging import ControllerLogger
from controller.ssh import SshConfig, SshTarget
from controller.ingest_receiver_ssh import ReceiverLogPollerSSH
from controller.ingest_tc_ssh import TcStatsPollerSSH
from controller.state import EwmaState
from controller.strategies.registry import REGISTRY
from controller.actuate_ssh import apply_policy_over_ssh

def _policy_hash(pol: Dict[str, Any]) -> str:
    # stable hash for “same proposal” detection
    s = json.dumps(pol, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _agg_receiver_records(records: List[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    """
    Aggregate latest periodic/final records by class using the most recent record seen.
    For Phase A validation, this simple approach is enough.
    """
    latest_by_class: Dict[str, Dict[str, Any]] = {}
    for r in records:
        rtype = r.get("type")
        if rtype not in ("periodic", "final"):
            continue
        cls = r.get("class")
        if not cls:
            continue
        ts = float(r.get("ts", 0.0))
        prev = latest_by_class.get(cls)
        if prev is None or ts >= float(prev.get("ts", 0.0)):
            latest_by_class[cls] = r

    out: Dict[str, Dict[str, float]] = {}
    for cls, r in latest_by_class.items():
        out[str(cls)] = {
            "throughput_bps": float(r.get("wire_bps_est", r.get("payload_bps", 0.0)) or 0.0),
            "loss_pct": float(r.get("loss_pct_est", 0.0) or 0.0),
            "owd_p95_ms": float(r.get("owd_p95_ms", 0.0) or 0.0),
            "owd_avg_ms": float(r.get("owd_avg_ms", 0.0) or 0.0),
        }
    return out


class _StopFlag:
    def __init__(self):
        self.stop = False
        self.signal_name: Optional[str] = None

    def handler(self, signum, _frame):
        self.stop = True
        self.signal_name = signal.Signals(signum).name


@dataclass
class ControllerApp:
    cfg: ControllerConfig

    def run(self) -> int:
        assert self.cfg.bottleneck_device is not None
        assert self.cfg.receiver_device is not None
        assert self.cfg.iface is not None

        ssh_cfg = SshConfig(
            key_path=self.cfg.ssh_key_path,
            args=self.cfg.ssh_args or [],
        )

        bottleneck = SshTarget(user=self.cfg.bottleneck_device.user, ip=self.cfg.bottleneck_device.ip)
        receiver = SshTarget(user=self.cfg.receiver_device.user, ip=self.cfg.receiver_device.ip)

        # Receiver remote path: receiver writes ./logs/receiver.jsonl under its dest dir in your runner
        rx_remote = f"{self.cfg.receiver_device.dest}/logs/receiver.jsonl"

        rx_poller = ReceiverLogPollerSSH(
            target=receiver,
            ssh_cfg=ssh_cfg,
            remote_log_path=rx_remote,
        )

        tc_poller = TcStatsPollerSSH(
            target=bottleneck,
            ssh_cfg=ssh_cfg,
            router_dest_dir=self.cfg.bottleneck_device.dest,
            iface=self.cfg.iface,
        )

        log_path = str(Path(self.cfg.results_dir) / self.cfg.controller_log_name)
        print(f"[controller] logging to: {log_path}", flush=True)
        logger = ControllerLogger(path=log_path)
        with open(self.cfg.policy_path, "r") as f:
            current_policy = json.load(f)

        ewma_state = EwmaState(alpha=self.cfg.ewma_alpha)
        strategy_cls = REGISTRY.get(self.cfg.strategy_name)
        if strategy_cls is None:
            logger.log_stop(f"exception:ValueError:unknown_strategy:{self.cfg.strategy_name}")
            return 2

        strategy = strategy_cls(self.cfg)

        ctrl_state = {
            "last_decision_s": -1e9,
            "last_apply_s": -1e9,
            "last_proposed_s": -1e9,
            "last_proposed_hash": None,
            "last_proposed_policy": None,
        }


        stop = _StopFlag()
        signal.signal(signal.SIGINT, stop.handler)
        signal.signal(signal.SIGTERM, stop.handler)

        logger.log_start(self.cfg.run_id, {
            "bottleneck": {"name": self.cfg.bottleneck_device.name, "ip": self.cfg.bottleneck_device.ip, "iface": self.cfg.iface},
            "receiver": {"name": self.cfg.receiver_device.name, "ip": self.cfg.receiver_device.ip, "log": rx_remote},
            "timing": {"poll_interval_s": self.cfg.poll_interval_s, "control_interval_s": self.cfg.control_interval_s},
            "link_mbit": self.cfg.link_mbit,
        })

        t0 = time.monotonic()
        last_tc_poll = 0.0

        try:
            while True:
                if stop.stop:
                    logger.log_stop(f"signal:{stop.signal_name}")
                    break

                if self.cfg.stop_file and os.path.exists(self.cfg.stop_file):
                    logger.log_stop(f"stop_file:{self.cfg.stop_file}")
                    break

                # 1) poll receiver new JSONL records
                rx_new = rx_poller.poll(timeout_s=10.0)

                rx_agg = _agg_receiver_records(rx_new)
                ewma = ewma_state.update_from_receiver_agg(rx_agg) if rx_agg else {}

                # 2) poll tc
                tc_raw, tc_delta = tc_poller.poll(timeout_s=10.0)

                now_rel = round(time.monotonic() - t0, 3)

                obs = {
                    "t_rel_s": now_rel,
                    "rx_agg": rx_agg,
                    "ewma": ewma,
                    "tc_delta": tc_delta,
                }

                # 3) log tick
                logger.log_tick({
                    "t_rel_s": now_rel,
                    "rx_new_n": len(rx_new),
                    "rx_agg": rx_agg,
                    "ewma": ewma,
                    "tc_delta": tc_delta,
                    "rx_poll_rc": getattr(rx_poller, "last_rc", None),
                    "rx_poll_err": getattr(rx_poller, "last_err", ""),
                    "tc_poll_ok": bool(tc_raw),
                })

                # 4) decision every control interval
                if (now_rel - float(ctrl_state["last_decision_s"])) >= float(self.cfg.control_interval_s):
                    ctrl_state["last_decision_s"] = now_rel

                    # In dry-run, feed last proposed policy back in so proposals evolve over time
                    effective_policy = current_policy
                    if not self.cfg.apply_enabled:
                        effective_policy = ctrl_state.get("last_proposed_policy") or current_policy

                    decision = strategy.decide(obs=obs, state=ctrl_state, current_policy=effective_policy)

                    # Log the decision (exactly once)
                    logger.log_decision({
                        "t_rel_s": now_rel,
                        "strategy": self.cfg.strategy_name,
                        "action": decision.action,
                        "reason": decision.reason,
                        "metrics": decision.metrics,
                        "proposed_policy": decision.new_policy if decision.new_policy else None,
                        "apply_enabled": bool(self.cfg.apply_enabled),
                    })

                    # Virtual apply for dry-run: record and advance the "effective current policy"
                    if (not self.cfg.apply_enabled) and decision.action == "propose" and decision.new_policy is not None:
                        h = _policy_hash(decision.new_policy)
                        last_h = ctrl_state.get("last_proposed_hash")

                        if h != last_h:
                            ctrl_state["last_proposed_hash"] = h
                            ctrl_state["last_proposed_policy"] = decision.new_policy
                            ctrl_state["last_proposed_s"] = now_rel

                            logger.write({
                                "type": "dryrun_apply",
                                "t_rel_s": now_rel,
                                "strategy": self.cfg.strategy_name,
                                "proposal_hash": h,
                            })


                    if self.cfg.apply_enabled and decision.new_policy is not None and decision.action in ("propose", "apply"):

                        # Don’t spam re-applying identical policies
                        new_h = _policy_hash(decision.new_policy)
                        last_applied_h = ctrl_state.get("last_applied_hash")
                        if new_h == last_applied_h:
                            logger.write({
                                "type": "apply_skip",
                                "t_rel_s": now_rel,
                                "reason": "same_policy_hash",
                                "proposal_hash": new_h,
                            })
                        else:
                            logger.write({
                                "type": "apply_attempt",
                                "t_rel_s": now_rel,
                                "strategy": self.cfg.strategy_name,
                                "proposal_hash": new_h,
                            })

                            # Use the same router we poll tc from
                            target = tc_poller.target
                            ssh_cfg = tc_poller.ssh_cfg

                            res = apply_policy_over_ssh(
                                target=target,
                                ssh_cfg=ssh_cfg,
                                policy=decision.new_policy,
                                remote_policy_path="/tmp/policy.json",
                                apply_py_path="/root/testbed/qos/apply.py",
                                verify_show_py=f"{tc_poller.router_dest_dir}/show.py",  # you already store router_dest_dir
                                iface=tc_poller.iface,
                                timeout_s=20.0,
                            )

                            logger.write({
                                "type": "apply_result",
                                "t_rel_s": now_rel,
                                "strategy": self.cfg.strategy_name,
                                "proposal_hash": new_h,
                                "ok": bool(res.ok),
                                "rc": int(res.rc),
                                "stdout": res.stdout[-2000:],  # keep logs bounded
                                "stderr": res.stderr[-2000:],
                                "remote_policy_path": res.remote_policy_path,
                            })

                            if res.ok:
                                ctrl_state["last_apply_s"] = now_rel
                                ctrl_state["last_applied_hash"] = new_h
                                current_policy = decision.new_policy  # IMPORTANT: advance current policy

                                if res.verify_json is not None:
                                    logger.write({
                                        "type": "apply_verify",
                                        "t_rel_s": now_rel,
                                        "strategy": self.cfg.strategy_name,
                                        "proposal_hash": new_h,
                                        "show": res.verify_json,
                                    })
                            else:
                                # If apply failed, do NOT advance current_policy / last_apply_s
                                pass

                time.sleep(max(0.05, float(self.cfg.poll_interval_s)))

        except Exception as e:
            logger.log_stop(f"exception:{type(e).__name__}:{e}")
            return 2


        return 0
