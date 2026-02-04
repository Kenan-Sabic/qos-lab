# controller/strategies/base.py
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict

from controller.config import ControllerConfig
from controller.decision import Decision


class Strategy(ABC):
    def __init__(self, cfg: ControllerConfig):
        self.cfg = cfg

    @abstractmethod
    def decide(
        self,
        obs: Dict[str, Any],
        state: Dict[str, Any],
        current_policy: Dict[str, Any],
    ) -> Decision:
        """
        obs: current observation snapshot (rx_agg, ewma, tc_delta, time, etc.)
        state: controller state (hold timers, last_decision, etc.)
        current_policy: current policy dict (starting from policy.json; later updated on apply)
        """
        raise NotImplementedError
