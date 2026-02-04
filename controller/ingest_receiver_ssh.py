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
    last_rc = None
    last_err = ""


    def poll(self, timeout_s: float = 10.0) -> List[Dict[str, Any]]:
        """
        Fetch new JSONL records appended since the last poll.
        Uses a 1-based line cursor for tail -n +N semantics.
        """
        if self.line_cursor < 1:
            self.line_cursor = 1

        cmd = f"test -f '{self.remote_log_path}' && tail -n +{self.line_cursor} '{self.remote_log_path}' || true"
        rc, out, err = ssh_exec(self.target, cmd, self.ssh_cfg, timeout_s=timeout_s)

        # expose poll health
        self.last_rc = rc
        self.last_err = (err or "").strip()[:200]

        if rc != 0:
            return []

        lines = [ln for ln in out.splitlines() if ln.strip()]
        if not lines:
            return []

        # advance cursor by raw lines read (even if some are malformed)
        self.line_cursor += len(lines)

        recs: List[Dict[str, Any]] = []
        for ln in lines:
            try:
                recs.append(json.loads(ln))
            except Exception:
                continue
        return recs
