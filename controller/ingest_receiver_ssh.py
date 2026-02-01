# controller/ingest_receiver_ssh.py
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from controller.ssh import SshConfig, SshTarget, ssh_exec


@dataclass
class ReceiverLogPollerSSH:
    target: SshTarget
    ssh_cfg: SshConfig
    remote_log_path: str
    line_cursor: int = 1  # 1-based line number for `tail -n +N`

    def poll(self, timeout_s: float = 10.0) -> List[Dict[str, Any]]:
        """
        Fetch new JSONL records appended since the last poll.
        Uses a line cursor (simple and robust for typical log sizes).
        """
        cmd = f"test -f '{self.remote_log_path}' && tail -n +{self.line_cursor} '{self.remote_log_path}' || true"
        rc, out, err = ssh_exec(self.target, cmd, self.ssh_cfg, timeout_s=timeout_s)
        if rc != 0:
            # Caller can log err; keep poller resilient
            return []

        lines = [ln for ln in out.splitlines() if ln.strip()]
        if not lines:
            return []

        self.line_cursor += len(lines)

        recs: List[Dict[str, Any]] = []
        for ln in lines:
            try:
                recs.append(json.loads(ln))
            except Exception:
                # ignore malformed line
                continue
        return recs
