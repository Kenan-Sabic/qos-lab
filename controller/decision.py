# controller/decision.py
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class Decision:
    """
    Strategy output.
    - action: "noop" or "propose" (dry-run) or later "apply"
    - new_policy: a dict matching your qos/policy.json schema (if action != noop)
    """
    action: str  # "noop" | "propose" | "apply"
    reason: str
    metrics: Dict[str, Any] = field(default_factory=dict)
    new_policy: Optional[Dict[str, Any]] = None
