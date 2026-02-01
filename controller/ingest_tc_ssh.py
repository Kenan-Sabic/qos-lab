# controller/ingest_tc_ssh.py
import json
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from controller.ssh import SshConfig, SshTarget, ssh_exec


@dataclass
class TcStatsPollerSSH:
    target: SshTarget
    ssh_cfg: SshConfig
    router_dest_dir: str   # e.g. /root/testbed/qos (contains show.py)
    iface: str

    _prev: Optional[Dict[str, Dict[str, int]]] = None  # class -> counters

    def poll(self, timeout_s: float = 10.0) -> Tuple[Dict[str, Dict[str, int]], Dict[str, Dict[str, int]]]:
        """
        Returns (raw_counters, deltas) per class.
        raw_counters[class] = {"bytes":..,"pkts":..,"dropped":..,"overlimits":..}
        deltas[class] = same keys but delta since last poll (0 if first poll)
        """
        cmd = f"python3 '{self.router_dest_dir}/show.py' --iface '{self.iface}'"
        rc, out, err = ssh_exec(self.target, cmd, self.ssh_cfg, timeout_s=timeout_s)
        if rc != 0 or not out.strip():
            return {}, {}

        try:
            data = json.loads(out)
        except Exception:
            return {}, {}

        classes = (data.get("classes") or {})
        raw: Dict[str, Dict[str, int]] = {}
        for cls, c in classes.items():
            raw[str(cls)] = {
                "bytes": int(c.get("bytes", 0)),
                "pkts": int(c.get("pkts", 0)),
                "dropped": int(c.get("dropped", 0)),
                "overlimits": int(c.get("overlimits", 0)),
            }

        deltas: Dict[str, Dict[str, int]] = {}
        if self._prev is None:
            for cls, c in raw.items():
                deltas[cls] = {k: 0 for k in c.keys()}
        else:
            for cls, c in raw.items():
                prev = self._prev.get(cls, {})
                deltas[cls] = {k: max(0, c[k] - int(prev.get(k, 0))) for k in c.keys()}

        self._prev = raw
        return raw, deltas
