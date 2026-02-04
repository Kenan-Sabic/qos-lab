# controller/strategies/registry.py
from __future__ import annotations

from typing import Dict, Type

from controller.strategies.base import Strategy
from controller.strategies.threshold_v1 import ThresholdV1Strategy
# from controller.strategies.heuristic_ewma import HeuristicEwmaStrategy  # if you already have it


REGISTRY: Dict[str, Type[Strategy]] = {
    "threshold_v1": ThresholdV1Strategy,
    # "heuristic_ewma": HeuristicEwmaStrategy,
}
