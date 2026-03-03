# controller/strategies/threshold_v1.py
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Dict, Optional

from controller.decision import Decision
from controller.strategies.base import Strategy
from controller.config import ControllerConfig

def _get_src(obs: Dict[str, Any], use_ewma: bool) -> Dict[str, Any]:
    """
    Returns per-class dict-of-metrics.
    - EWMA: obs["ewma"][class] has *_ewma keys (thr_bps_ewma, loss_pct_ewma, owd_p95_ms_ewma)
    - RAW:  obs["rx_agg"][class] has raw keys (throughput_bps, loss_pct, owd_p95_ms)
    """
    src = obs.get("ewma") if use_ewma else obs.get("rx_agg")
    return src if isinstance(src, dict) else {}


def _get_cls_from_src(src: Dict[str, Any], cls_name: str) -> Dict[str, Any]:
    v = src.get(cls_name)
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




class ThresholdCore(Strategy):
    """
    V1 threshold heuristic core.
    Controlled by use_ewma:
      - False: use obs["rx_agg"]
      - True : use obs["ewma"] (fallback to raw keys within the class dict if ewma key missing)
    """

    def __init__(self, cfg, use_ewma: bool = True):
        super().__init__(cfg)
        self.use_ewma = bool(use_ewma)

    def _pick(self, d: Dict[str, Any], ewma_key: str, raw_key: str) -> Optional[float]:
        if self.use_ewma:
            v = _num(d, ewma_key)
            if v is not None:
                return v
        return _num(d, raw_key)

    def decide(self, obs: Dict[str, Any], state: Dict[str, Any], current_policy: Dict[str, Any]) -> Decision:
        src = _get_src(obs, use_ewma=self.use_ewma)
        link_mbit = int(self.cfg.link_mbit or 0)

        pol = copy.deepcopy(current_policy)
        classes = pol.get("classes") or {}
        if not isinstance(classes, dict) or link_mbit <= 0:
            return Decision(action="noop", reason="invalid_policy_or_link", metrics={"link_mbit": link_mbit})

        def cls_present(name: str) -> bool:
            v = src.get(name)
            return isinstance(v, dict) and bool(v)

        voip_present = cls_present("voip")
        bulk_present = cls_present("bulk")

        voip = _get_cls_from_src(src, "voip")
        bulk = _get_cls_from_src(src, "bulk")

        voip_loss_raw = self._pick(voip, "loss_pct_ewma", "loss_pct")
        voip_owd      = self._pick(voip, "owd_p95_ms_ewma", "owd_p95_ms")

        bulk_loss_raw = self._pick(bulk, "loss_pct_ewma", "loss_pct")
        bulk_owd      = self._pick(bulk, "owd_p95_ms_ewma", "owd_p95_ms")
        bulk_thr_bps  = self._pick(bulk, "thr_bps_ewma", "throughput_bps") or 0.0
        bulk_util = (bulk_thr_bps / (float(link_mbit) * 1e6)) if (bulk_present and link_mbit > 0) else 0.0

        # convert loss to percent-points (0..100), accepting either fraction (0..1) or already-percent
        voip_loss_pct = _loss_to_pct(voip_loss_raw)
        bulk_loss_pct = _loss_to_pct(bulk_loss_raw)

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
            "use_ewma": bool(self.use_ewma),
            "voip_present": voip_present,
            "bulk_present": bulk_present,
            "voip_loss_pct": voip_loss_pct,
            "voip_owd_p95_ms": voip_owd,
            "bulk_loss_pct": bulk_loss_pct,
            "bulk_owd_p95_ms": bulk_owd,
            "bulk_thr_bps": bulk_thr_bps,
            "bulk_util": bulk_util,
            "bulk_tc_drop": bulk_tc_drop,
            "bulk_tc_overlimits": bulk_tc_over,

            # thresholds/config echoed for traceability
            "loss_threshold_pct": float(self.cfg.loss_threshold_pct),
            "bulk_loss_threshold_pct": float(self.cfg.bulk_loss_threshold_pct),
            "voip_owd_threshold_ms": float(self.cfg.voip_owd_threshold_ms),
            "tc_drop_threshold": int(self.cfg.tc_drop_threshold),
            "tc_overlimit_threshold": int(self.cfg.tc_overlimit_threshold),
            "trigger_consecutive": int(self.cfg.trigger_consecutive),
        }

        # ---- debounce state ----
        state.setdefault("voip_bad_streak", 0)
        state.setdefault("bulk_bad_streak", 0)

        # ---- bulk congestion signals ----
        bulk_loss_bad = (bulk_loss_pct is not None) and (bulk_loss_pct > float(self.cfg.bulk_loss_threshold_pct))
        def _as_int(x):
            try: return int(x)
            except: return None
        bulk_tc_drop_i = _as_int(bulk_tc_drop)
        bulk_tc_over_i = _as_int(bulk_tc_over)
        bulk_drop_bad = (bulk_tc_drop_i is not None) and (bulk_tc_drop_i > int(self.cfg.tc_drop_threshold))
        bulk_over_bad = (bulk_tc_over_i is not None) and (bulk_tc_over_i > int(self.cfg.tc_overlimit_threshold))

        # only trust overlimits if bulk is actually utilizing most of the link
        bulk_over_congest = bulk_over_bad and (bulk_util >= 0.90)

        bulk_bad_for_bulk_only = bulk_loss_bad or bulk_drop_bad or bulk_over_congest
        bulk_bad_for_voip = (
            (bulk_loss_pct is not None and bulk_loss_pct > float(self.cfg.loss_threshold_pct))
            or bulk_drop_bad
            or bulk_over_congest
        )

        # ---- voip triggers ----
        voip_loss_bad = (voip_loss_pct is not None) and (voip_loss_pct > float(self.cfg.loss_threshold_pct))
        voip_owd_bad  = (voip_owd is not None) and (voip_owd > float(self.cfg.voip_owd_threshold_ms))

        now_s = float(obs.get("t_rel_s", 0.0))
        last_apply_s = float(state.get("last_apply_s", -1e9))
        if (now_s - last_apply_s) < float(self.cfg.min_hold_s):
            metrics.update({"min_hold_s": float(self.cfg.min_hold_s), "since_last_apply_s": now_s - last_apply_s})
            return Decision(action="noop", reason="min_hold_active", metrics=metrics)

        # ---- decision logic ----
        if voip_present:
            congested = bulk_bad_for_voip
            want_act = voip_loss_bad or voip_owd_bad or congested

            state["voip_bad_streak"] = state["voip_bad_streak"] + 1 if want_act else 0
            metrics.update({"voip_bad_streak": state["voip_bad_streak"], "congested": bool(congested)})

            if state["voip_bad_streak"] < int(self.cfg.trigger_consecutive):
                return Decision(action="noop", reason="voip_debounce", metrics=metrics)

            # propose voip protection
            classes.setdefault("voip", {})
            classes.setdefault("bulk", {})
            v = classes["voip"]
            b = classes["bulk"]

            voip_min  = int(v.get("min_mbit", 0))
            bulk_min  = int(b.get("min_mbit", 0))
            bulk_ceil = int(b.get("ceil_mbit", link_mbit))

            max_step = float(self.cfg.max_step_frac)
            voip_step = max(1, int(round(voip_min * max_step))) if voip_min > 0 else max(1, int(round(link_mbit * 0.02)))
            bulk_step = max(1, int(round(bulk_min * max_step))) if bulk_min > 0 else voip_step

            new_voip_min  = min(link_mbit, max(int(self.cfg.voip_min_floor_mbit), voip_min + voip_step))
            new_bulk_min  = max(0, bulk_min - bulk_step)
            new_bulk_ceil = min(link_mbit, max(new_voip_min, bulk_ceil - bulk_step))

            v["min_mbit"] = int(new_voip_min)
            b["min_mbit"] = int(new_bulk_min)
            b["ceil_mbit"] = int(new_bulk_ceil)
            pol["classes"] = classes

            metrics.update({
                "voip_min_before": voip_min, "voip_min_after": new_voip_min,
                "bulk_min_before": bulk_min, "bulk_min_after": new_bulk_min,
                "bulk_ceil_before": bulk_ceil, "bulk_ceil_after": new_bulk_ceil,
                "voip_step_mbit": voip_step, "bulk_step_mbit": bulk_step,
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

        # ---- bulk-only mode ----
        want_act = bulk_bad_for_bulk_only
        state["bulk_bad_streak"] = state["bulk_bad_streak"] + 1 if want_act else 0
        metrics.update({"bulk_bad_streak": state["bulk_bad_streak"]})

        if state["bulk_bad_streak"] < int(self.cfg.trigger_consecutive):
            return Decision(action="noop", reason="bulk_debounce", metrics=metrics)

        classes.setdefault("bulk", {})
        b = classes["bulk"]
        bulk_ceil = int(b.get("ceil_mbit", link_mbit))
        bulk_min  = int(b.get("min_mbit", 0))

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

class ThresholdRawV1Strategy(ThresholdCore):
    def __init__(self, cfg):
        super().__init__(cfg, use_ewma=False)

class ThresholdEwmaV1Strategy(ThresholdCore):
    def __init__(self, cfg):
        super().__init__(cfg, use_ewma=True)


