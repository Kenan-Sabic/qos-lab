# controller/inventory.py
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from controller.config import ControllerConfig, TargetDevice


def _load_json(path: str) -> Dict[str, Any]:
    return json.loads(Path(path).read_text())


def _devices_with_tag(inv: Dict[str, Any], tag: str) -> List[Dict[str, Any]]:
    return [d for d in inv.get("devices", []) if tag in d.get("tags", [])]


def _resolve_iface_from_device(dev: Dict[str, Any]) -> Optional[str]:
    qos = dev.get("qos") or {}

    # preferred single-iface key (if you later adopt it)
    v = qos.get("egress_iface")
    if isinstance(v, str) and v:
        return v

    # your current schema
    v = qos.get("default_iface")
    if isinstance(v, str) and v:
        return v

    v = qos.get("egress_ifaces")
    if isinstance(v, list) and v and isinstance(v[0], str) and v[0]:
        return v[0]

    return None


def _to_target_device(dev: Dict[str, Any], qos_iface: str) -> TargetDevice:
    return TargetDevice(
        name=str(dev["name"]),
        user=str(dev["user"]),
        ip=str(dev["ip"]),
        dest=str(dev["dest"]),
        tags=list(dev.get("tags", [])),
        qos_iface=str(qos_iface),
    )


def resolve_devices_and_policy(cfg: ControllerConfig) -> ControllerConfig:
    inv = _load_json(cfg.inventory_path)
    policy = _load_json(cfg.policy_path)

    # --- bottleneck device ---
    bdevs = _devices_with_tag(inv, cfg.bottleneck_tag)
    if len(bdevs) != 1:
        raise SystemExit(f"Expected exactly 1 device tagged '{cfg.bottleneck_tag}', found {len(bdevs)}")

    bdev_raw = bdevs[0]
    iface = _resolve_iface_from_device(bdev_raw) or policy.get("iface")
    if not iface:
        raise SystemExit("Could not resolve QoS iface (set device.qos.default_iface / egress_iface(s), or policy.json iface)")

    cfg.bottleneck_device = _to_target_device(bdev_raw, qos_iface=str(iface))
    cfg.iface = str(iface)

    # --- receiver device ---
    rdevs = _devices_with_tag(inv, cfg.receiver_tag)
    if len(rdevs) != 1:
        raise SystemExit(f"Expected exactly 1 device tagged '{cfg.receiver_tag}', found {len(rdevs)}")
    rdev_raw = rdevs[0]
    # receiver doesn’t need qos_iface; keep it same as cfg.iface for convenience (or set to "")
    cfg.receiver_device = _to_target_device(rdev_raw, qos_iface=str(cfg.iface))

    # --- policy link ---
    try:
        cfg.link_mbit = int(policy.get("link_mbit", 0)) or None
    except Exception:
        cfg.link_mbit = None
    if cfg.link_mbit is None:
        raise SystemExit("policy.json missing/invalid link_mbit")

    # sanity: controller log goes under results
    if not cfg.controller_log_name:
        cfg.controller_log_name = "controller.jsonl"

    return cfg
