from controller.strategies.threshold_core import ThresholdCore
from controller.config import ControllerConfig


class ThresholdRawV1Strategy(ThresholdCore):
    """Threshold heuristic using raw receiver metrics."""
    def __init__(self, cfg: ControllerConfig):
        super().__init__(cfg, use_ewma=False)


class ThresholdEwmaV1Strategy(ThresholdCore):
    """Threshold heuristic using EWMA-smoothed receiver metrics."""
    def __init__(self, cfg: ControllerConfig):
        super().__init__(cfg, use_ewma=True)
