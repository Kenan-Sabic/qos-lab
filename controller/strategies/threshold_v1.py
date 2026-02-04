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

        # Policy expected shape: {"link_mbit":..., "classes": {"voip": {"min":..,"ceil":..}, ...}}
        pol = copy.deepcopy(current_policy)
        classes = pol.get("classes") or {}
        if not isinstance(classes, dict) or link_mbit <= 0:
            return Decision(action="noop", reason="invalid_policy_or_link", metrics={"link_mbit": link_mbit})

        # Presence flags (avoid logging "0.0" for missing classes)
        voip_present = isinstance(ewma.get("voip"), dict) and bool(ewma.get("voip"))
        bulk_present = isinstance(ewma.get("bulk"), dict) and bool(ewma.get("bulk"))

        voip = _get_cls(ewma, "voip")
        bulk = _get_cls(ewma, "bulk")

        voip_loss = (_num(voip, "loss_pct_ewma") or _num(voip, "loss_pct")) if voip_present else None
        voip_owd  = (_num(voip, "owd_p95_ms_ewma") or _num(voip, "owd_p95_ms")) if voip_present else None

        bulk_loss = (_num(bulk, "loss_pct_ewma") or _num(bulk, "loss_pct")) if bulk_present else None
        bulk_owd  = (_num(bulk, "owd_p95_ms_ewma") or _num(bulk, "owd_p95_ms")) if bulk_present else None

        voip_loss_pct = _loss_to_pct(voip_loss)
        bulk_loss_pct = _loss_to_pct(bulk_loss)

        # Optional corroboration from tc (only if present)
        tc_delta = obs.get("tc_delta") or {}
        bulk_tc_drop = None
        if isinstance(tc_delta, dict):
            b = tc_delta.get("bulk")
            if isinstance(b, dict):
                bulk_tc_drop = b.get("dropped")

        metrics = {
            "voip_present": voip_present,
            "bulk_present": bulk_present,
            "voip_loss_pct": voip_loss_pct,
            "voip_owd_p95_ms": voip_owd,
            "bulk_loss_pct": bulk_loss_pct,
            "bulk_owd_p95_ms": bulk_owd,
            "bulk_tc_drop": bulk_tc_drop,
            "loss_threshold_pct": float(self.cfg.loss_threshold_pct),
            "voip_owd_threshold_ms": float(self.cfg.voip_owd_threshold_ms),
            "tc_drop_threshold": int(self.cfg.tc_drop_threshold),
        }

        # --- Trigger conditions ---
        loss_bad = False
        owd_bad = False

        # Primary: protect VoIP (only if VoIP is present)
        if voip_present:
            loss_bad = (voip_loss_pct is not None) and (voip_loss_pct > float(self.cfg.loss_threshold_pct))
            owd_bad = (voip_owd is not None) and (voip_owd > float(self.cfg.voip_owd_threshold_ms))

            if not (loss_bad or owd_bad):
                return Decision(action="noop", reason="within_thresholds", metrics=metrics)

        else:
            # Secondary: bulk-only congestion trigger (use EWMA loss and/or tc drops)
            bulk_loss_bad = (bulk_loss_pct is not None) and (bulk_loss_pct > float(self.cfg.loss_threshold_pct))
            bulk_drop_bad = isinstance(bulk_tc_drop, int) and (bulk_tc_drop > int(self.cfg.tc_drop_threshold))
            if not (bulk_loss_bad or bulk_drop_bad):
                return Decision(action="noop", reason="within_thresholds", metrics=metrics)

        # Hold-down
        now_s = float(obs.get("t_rel_s", 0.0))
        last_apply_s = float(state.get("last_apply_s", -1e9))
        min_hold_s = float(self.cfg.min_hold_s)
        if (now_s - last_apply_s) < min_hold_s:
            metrics.update({"min_hold_s": min_hold_s, "since_last_apply_s": now_s - last_apply_s})
            return Decision(action="noop", reason="min_hold_active", metrics=metrics)

        # Step sizes (bounded change)
        max_step = float(self.cfg.max_step_frac)

        # Ensure class dicts exist
        for cname in ("voip", "bulk"):
            classes.setdefault(cname, {})
            if "min" not in classes[cname]:
                classes[cname]["min"] = 0
            if "ceil" not in classes[cname]:
                classes[cname]["ceil"] = link_mbit

        voip_min = int(classes["voip"].get("min", 0))
        bulk_min = int(classes["bulk"].get("min", 0))
        bulk_ceil = int(classes["bulk"].get("ceil", link_mbit))

        # Step based on current bulk min (fallback to ~2% of link)
        bulk_step = max(1, int(round(bulk_min * max_step))) if bulk_min > 0 else max(1, int(round(link_mbit * 0.02)))
        voip_step = max(1, int(round(voip_min * max_step))) if voip_min > 0 else bulk_step

        # --- Actuation proposal ---
        if voip_present:
            # Increase VoIP min, decrease bulk min/ceil
            new_voip_min = voip_min + voip_step
            new_voip_min = max(new_voip_min, int(self.cfg.voip_min_floor_mbit))
            new_voip_min = min(new_voip_min, link_mbit)

            new_bulk_min = max(0, bulk_min - bulk_step)
            new_bulk_ceil = max(new_voip_min, bulk_ceil - bulk_step)
            new_bulk_ceil = min(new_bulk_ceil, link_mbit)

            classes["voip"]["min"] = int(new_voip_min)
            classes["bulk"]["min"] = int(new_bulk_min)
            classes["bulk"]["ceil"] = int(new_bulk_ceil)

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
            })

            if loss_bad and owd_bad:
                reason = "voip_loss_and_delay_triggered"
            elif loss_bad:
                reason = "voip_loss_triggered"
            else:
                reason = "voip_delay_triggered"

            return Decision(action="propose", reason=reason, metrics=metrics, new_policy=pol)

        else:
            # Bulk-only: reduce bulk ceil gently to mitigate congestion
            new_bulk_ceil = max(1, bulk_ceil - bulk_step)
            new_bulk_ceil = min(new_bulk_ceil, link_mbit)

            classes["bulk"]["ceil"] = int(new_bulk_ceil)
            pol["classes"] = classes

            metrics.update({
                "bulk_ceil_before": bulk_ceil,
                "bulk_ceil_after": new_bulk_ceil,
                "bulk_step_mbit": bulk_step,
            })

            return Decision(action="propose", reason="bulk_congestion_triggered", metrics=metrics, new_policy=pol)

