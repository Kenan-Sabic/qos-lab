from __future__ import annotations

from typing import Dict, Type

from controller.strategies.base import Strategy
from controller.strategies.threshold_v1 import ThresholdRawV1Strategy, ThresholdEwmaV1Strategy

REGISTRY: Dict[str, Type[Strategy]] = {
    "threshold_raw_v1": ThresholdRawV1Strategy,
    "threshold_ewma_v1": ThresholdEwmaV1Strategy,

    # default alias (recommended)
    "threshold_v1": ThresholdEwmaV1Strategy,
}
