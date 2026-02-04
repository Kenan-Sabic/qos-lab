# controller/logging.py
import json
import os
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class ControllerLogger:
    path: str

    def __post_init__(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)

    def write(self, rec: Dict[str, Any]) -> None:
        rec = dict(rec)
        rec.setdefault("ts_wall", time.time())
        with open(self.path, "a", buffering=1) as f:
            f.write(json.dumps(rec, separators=(",", ":"), ensure_ascii=False) + "\n")

    def log_start(self, run_id: str, meta: Dict[str, Any]) -> None:
        self.write({"type": "controller_start", "run_id": run_id, "meta": meta})

    def log_tick(self, tick: Dict[str, Any]) -> None:
        self.write({"type": "tick", **tick})

    def log_stop(self, reason: str) -> None:
        self.write({"type": "controller_stop", "reason": reason})


    def log_decision(self, payload: Dict[str, Any]) -> None:
        self.write({"type": "decision", **payload})

