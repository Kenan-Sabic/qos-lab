# controller/state.py
from dataclasses import dataclass, field
from typing import Dict, Any, Optional


def ewma(prev: Optional[float], x: float, alpha: float) -> float:
    return x if prev is None else (alpha * x + (1 - alpha) * prev)


@dataclass
class EwmaState:
    alpha: float
    # per-class ewma values
    thr_bps: Dict[str, float] = field(default_factory=dict)
    loss_pct: Dict[str, float] = field(default_factory=dict)
    voip_owd_p95_ms: Dict[str, float] = field(default_factory=dict)

    def update_from_receiver_agg(self, per_class: Dict[str, Dict[str, float]]) -> Dict[str, Dict[str, float]]:
        """
        per_class[class] expected keys:
          - throughput_bps
          - loss_pct
          - owd_p95_ms (optional)
        Returns a dict of ewma values (same shape).
        """
        out: Dict[str, Dict[str, float]] = {}
        for cls, m in per_class.items():
            t = float(m.get("throughput_bps", 0.0))
            l = float(m.get("loss_pct", 0.0))
            o95 = float(m.get("owd_p95_ms", 0.0))

            self.thr_bps[cls] = ewma(self.thr_bps.get(cls), t, self.alpha)
            self.loss_pct[cls] = ewma(self.loss_pct.get(cls), l, self.alpha)

            # Track p95 mainly for voip but keep per class if present
            self.voip_owd_p95_ms[cls] = ewma(self.voip_owd_p95_ms.get(cls), o95, self.alpha)

            out[cls] = {
                "thr_bps_ewma": self.thr_bps[cls],
                "loss_pct_ewma": self.loss_pct[cls],
                "owd_p95_ms_ewma": self.voip_owd_p95_ms[cls],
            }
        return out
