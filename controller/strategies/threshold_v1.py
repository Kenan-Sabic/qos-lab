# controller/strategies/threshold_v1.py
from __future__ import annotations

import copy
from typing import Any, Dict, Optional

from controller.decision import Decision
from controller.strategies.base import Strategy


def _get_cls(ewma: Dict[str, Any], cls_name: str) -> Dict[str, Any]:
    v = ewma.get(cls_name)
    return v if isinstance(v, dict) else {}

def _loss_to_pct(x: Optional[float]) -> Optional[float]:
    """Convert loss to percent (0-100). Accepts either fraction (0-1) or percent (0-100)."""
    if x is None:
        return None
    # Heuristic: if <=1.0, treat as fraction; else already percent
    return x * 100.0 if x <= 1.0 else x


def _num(d: Dict[str, Any], key: str) -> Optional[float]:
    v = d.get(key)
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _clamp_int(x: float, lo: int, hi: int) -> int:
    return int(max(lo, min(hi, round(x))))


class ThresholdV1Strategy(Strategy):
    """
    V1: Threshold heuristic, using EWMA receiver metrics.
    - If VoIP delay p95 or loss is too high: raise voip min, lower bulk min/ceil.
    - Else: noop (for now).
    """


    def decide(self, obs: Dict[str, Any], state: Dict[str, Any], current_policy: Dict[str, Any]) -> Decision:
        ewma = obs.get("ewma") or {}
        link_mbit = int(self.cfg.link_mbit or 0)

        pol = copy.deepcopy(current_policy)
        classes = pol.get("classes") or {}
        if not isinstance(classes, dict) or link_mbit <= 0:
            return Decision(action="noop", reason="invalid_policy_or_link", metrics={"link_mbit": link_mbit})

        # ---- helpers ----
        def loss_to_pctpt(x: Optional[float]) -> Optional[float]:
            # receiver may output fraction (0..1). Convert to percent-points (0..100).
            if x is None:
                return None
            return x * 100.0 if x <= 1.0 else x

        def cls_present(name: str) -> bool:
            v = ewma.get(name)
            return isinstance(v, dict) and bool(v)

        voip_present = cls_present("voip")
        bulk_present = cls_present("bulk")

        voip = _get_cls(ewma, "voip")
        bulk = _get_cls(ewma, "bulk")

        voip_loss_raw = (_num(voip, "loss_pct_ewma") or _num(voip, "loss_pct")) if voip_present else None
        voip_owd = (_num(voip, "owd_p95_ms_ewma") or _num(voip, "owd_p95_ms")) if voip_present else None

        bulk_loss_raw = (_num(bulk, "loss_pct_ewma") or _num(bulk, "loss_pct")) if bulk_present else None
        bulk_owd = (_num(bulk, "owd_p95_ms_ewma") or _num(bulk, "owd_p95_ms")) if bulk_present else None

        voip_loss_pct = loss_to_pctpt(voip_loss_raw)
        bulk_loss_pct = loss_to_pctpt(bulk_loss_raw)

        bulk_thr_bps: float = 0.0
        bulk_util: float = 0.0

        if bulk_present:
        # ewma map uses thr_bps_ewma; rx_agg uses throughput_bps
            bulk_thr_bps = float(_num(bulk, "thr_bps_ewma") or _num(bulk, "throughput_bps") or 0.0)
            if link_mbit > 0:
                bulk_util = bulk_thr_bps / (float(link_mbit) * 1e6)


        # ---- tc corroboration ----
        tc_delta = obs.get("tc_delta") or {}
        bulk_tc_drop = None
        bulk_tc_over = None
        if isinstance(tc_delta, dict):
            b = tc_delta.get("bulk")
            if isinstance(b, dict):
                bulk_tc_drop = b.get("dropped")
                bulk_tc_over = b.get("overlimits")

        metrics = {
            "voip_present": voip_present,
            "bulk_present": bulk_present,
            "voip_loss_pct": voip_loss_pct,
            "voip_owd_p95_ms": voip_owd,
            "bulk_loss_pct": bulk_loss_pct,
            "bulk_owd_p95_ms": bulk_owd,
            "bulk_tc_drop": bulk_tc_drop,
            "bulk_tc_overlimits": bulk_tc_over,
            "loss_threshold_pct": float(self.cfg.loss_threshold_pct),               # VoIP threshold
            "bulk_loss_threshold_pct": float(self.cfg.bulk_loss_threshold_pct),     # Bulk-only threshold
            "voip_owd_threshold_ms": float(self.cfg.voip_owd_threshold_ms),
            "tc_drop_threshold": int(self.cfg.tc_drop_threshold),
            "tc_overlimit_threshold": int(self.cfg.tc_overlimit_threshold),
            "trigger_consecutive": int(self.cfg.trigger_consecutive),
            "bulk_thr_bps": bulk_thr_bps,
            "bulk_util": bulk_util,
        }

        # ---- debounce state ----
        state.setdefault("voip_bad_streak", 0)
        state.setdefault("bulk_bad_streak", 0)

        # Bulk “bad” criteria differs depending on whether VoIP exists
        bulk_thr_bps = 0.0
        util = 0.0
        if bulk_present:
            bulk_thr_bps = float(_num(bulk, "thr_bps_ewma") or _num(bulk, "throughput_bps") or 0.0)
            util = (bulk_thr_bps / (float(link_mbit) * 1e6)) if link_mbit > 0 else 0.0

        bulk_loss_bad = (bulk_loss_pct is not None) and (bulk_loss_pct > float(self.cfg.bulk_loss_threshold_pct))
        bulk_drop_bad = isinstance(bulk_tc_drop, int) and (bulk_tc_drop > int(self.cfg.tc_drop_threshold))
        bulk_over_bad = isinstance(bulk_tc_over, int) and (bulk_tc_over > int(self.cfg.tc_overlimit_threshold))

        # only trust overlimits if bulk is actually utilizing most of the link (e.g. >= 0.9)
        bulk_over_congest = bulk_over_bad and (util >= 0.90)

        bulk_bad_for_bulk_only = bulk_loss_bad or bulk_drop_bad or bulk_over_congest

        bulk_bad_for_voip = (
            (bulk_loss_pct is not None and bulk_loss_pct > float(self.cfg.loss_threshold_pct))
            or bulk_drop_bad
            or bulk_over_congest   # gated by util
        )


        # VoIP triggers (loss may be missing; then rely on delay or congestion proxy)
        voip_loss_bad = (voip_loss_pct is not None) and (voip_loss_pct > float(self.cfg.loss_threshold_pct))
        voip_owd_bad  = (voip_owd is not None) and (voip_owd > float(self.cfg.voip_owd_threshold_ms))

        now_s = float(obs.get("t_rel_s", 0.0))
        last_apply_s = float(state.get("last_apply_s", -1e9))
        if (now_s - last_apply_s) < float(self.cfg.min_hold_s):
            metrics.update({"min_hold_s": float(self.cfg.min_hold_s), "since_last_apply_s": now_s - last_apply_s})
            return Decision(action="noop", reason="min_hold_active", metrics=metrics)

        # Decide whether we *want* to act this cycle
        if voip_present:
            # Even if voip loss is missing, if congestion is present while voip exists -> protect voip
            congested = bulk_bad_for_voip
            want_act = voip_loss_bad or voip_owd_bad or congested

            if want_act:
                state["voip_bad_streak"] += 1
            else:
                state["voip_bad_streak"] = 0

            metrics.update({"voip_bad_streak": state["voip_bad_streak"], "congested": bool(congested)})

            if state["voip_bad_streak"] < int(self.cfg.trigger_consecutive):
                return Decision(action="noop", reason="voip_debounce", metrics=metrics)

            # ---- propose voip protection ----
            # Ensure dicts exist with correct schema
            classes.setdefault("voip", {})
            classes.setdefault("bulk", {})
            v = classes["voip"]
            b = classes["bulk"]

            voip_min = int(v.get("min_mbit", 0))
            bulk_min = int(b.get("min_mbit", 0))
            bulk_ceil = int(b.get("ceil_mbit", link_mbit))

            max_step = float(self.cfg.max_step_frac)
            voip_step = max(1, int(round(voip_min * max_step))) if voip_min > 0 else max(1, int(round(link_mbit * 0.02)))
            bulk_step = max(1, int(round(bulk_min * max_step))) if bulk_min > 0 else voip_step

            new_voip_min = min(link_mbit, max(int(self.cfg.voip_min_floor_mbit), voip_min + voip_step))
            new_bulk_min = max(0, bulk_min - bulk_step)
            new_bulk_ceil = min(link_mbit, max(new_voip_min, bulk_ceil - bulk_step))

            v["min_mbit"] = int(new_voip_min)
            b["min_mbit"] = int(new_bulk_min)
            b["ceil_mbit"] = int(new_bulk_ceil)

            pol["classes"] = classes

            metrics.update({
                "voip_min_before": voip_min,
                "voip_min_after": new_voip_min,
                "bulk_min_before": bulk_min,
                "bulk_min_after": new_bulk_min,
                "bulk_ceil_before": bulk_ceil,
                "bulk_ceil_after": new_bulk_ceil,
                "voip_step_mbit": voip_step,
                "bulk_step_mbit": bulk_step,
                "bulk_thr_bps": bulk_thr_bps,
                "bulk_util": bulk_util,
            })

            if voip_loss_bad and voip_owd_bad:
                reason = "voip_loss_and_delay_triggered"
            elif voip_loss_bad:
                reason = "voip_loss_triggered"
            elif voip_owd_bad:
                reason = "voip_delay_triggered"
            else:
                reason = "voip_protection_due_to_congestion"

            return Decision(action="propose", reason=reason, metrics=metrics, new_policy=pol)

        else:
            # Bulk-only mode
            want_act = bulk_bad_for_bulk_only
            if want_act:
                state["bulk_bad_streak"] += 1
            else:
                state["bulk_bad_streak"] = 0

            metrics.update({"bulk_bad_streak": state["bulk_bad_streak"]})

            if state["bulk_bad_streak"] < int(self.cfg.trigger_consecutive):
                return Decision(action="noop", reason="bulk_debounce", metrics=metrics)

            # ---- propose bulk stabilization: reduce bulk ceil ----
            classes.setdefault("bulk", {})
            b = classes["bulk"]
            bulk_ceil = int(b.get("ceil_mbit", link_mbit))
            bulk_min = int(b.get("min_mbit", 0))

            max_step = float(self.cfg.max_step_frac)
            bulk_step = max(1, int(round(bulk_min * max_step))) if bulk_min > 0 else max(1, int(round(link_mbit * 0.02)))

            new_bulk_ceil = min(link_mbit, max(1, bulk_ceil - bulk_step))
            b["ceil_mbit"] = int(new_bulk_ceil)

            pol["classes"] = classes

            metrics.update({
                "bulk_ceil_before": bulk_ceil,
                "bulk_ceil_after": new_bulk_ceil,
                "bulk_step_mbit": bulk_step,
            })

            return Decision(action="propose", reason="bulk_congestion_triggered", metrics=metrics, new_policy=pol)




