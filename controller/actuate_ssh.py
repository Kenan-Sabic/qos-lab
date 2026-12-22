# controller/actuate_ssh.py
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any, Dict, Optional

from controller.ssh import SshConfig, SshTarget, ssh_exec


@dataclass
class ApplyResult:
    ok: bool
    rc: int
    stdout: str
    stderr: str
    remote_policy_path: str
    verify_json: Optional[Dict[str, Any]] = None


def _b64_json(policy: Dict[str, Any]) -> str:
    raw = json.dumps(policy, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def apply_policy_over_ssh(
    *,
    target: SshTarget,
    ssh_cfg: SshConfig,
    policy: Dict[str, Any],
    remote_policy_path: str = "/tmp/policy.json",
    apply_py_path: str = "/root/testbed/qos/apply.py",
    verify_show_py: Optional[str] = "/root/testbed/qos/show.py",
    iface: Optional[str] = None,
    timeout_s: float = 20.0,
) -> ApplyResult:
    """
    Pushes policy JSON to router and runs apply.py.
    Optionally verifies by running show.py and parsing JSON.
    """

    b64 = _b64_json(policy)

    # 1) write policy file remotely
    # Prefer base64 decode (simple + safe). Fallback to python if base64 is missing.
    write_cmd = (
        f"(echo '{b64}' | base64 -d > '{remote_policy_path}')"
        f" || (python3 - <<'PY'\n"
        f"import base64,sys\n"
        f"data=base64.b64decode('{b64}')\n"
        f"open('{remote_policy_path}','wb').write(data)\n"
        f"PY\n)"
    )

    rc, out, err = ssh_exec(target, write_cmd, ssh_cfg, timeout_s=timeout_s)
    if rc != 0:
        return ApplyResult(
            ok=False, rc=rc, stdout=out, stderr=err, remote_policy_path=remote_policy_path
        )

    # 2) run apply.py on router
    apply_cmd = f"python3 '{apply_py_path}' '{remote_policy_path}'"
    rc, out, err = ssh_exec(target, apply_cmd, ssh_cfg, timeout_s=timeout_s)
    if rc != 0:
        return ApplyResult(
            ok=False, rc=rc, stdout=out, stderr=err, remote_policy_path=remote_policy_path
        )

    verify_json = None

    # 3) optional verify
    if verify_show_py:
        if iface is None:
            # allow policy to define iface, else default in show.py args can handle it
            iface = str(policy.get("iface") or "eth2")
        verify_cmd = f"python3 '{verify_show_py}' --iface '{iface}'"
        vrc, vout, verr = ssh_exec(target, verify_cmd, ssh_cfg, timeout_s=timeout_s)
        if vrc == 0 and vout.strip():
            try:
                verify_json = json.loads(vout)
            except Exception:
                verify_json = {"_raw": vout, "_err": verr}

    return ApplyResult(
        ok=True, rc=0, stdout=out, stderr=err, remote_policy_path=remote_policy_path, verify_json=verify_json
    )
