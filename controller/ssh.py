# controller/ssh.py
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Tuple


@dataclass(frozen=True)
class SshTarget:
    user: str
    ip: str

    @property
    def addr(self) -> str:
        return f"{self.user}@{self.ip}"


@dataclass(frozen=True)
class SshConfig:
    key_path: Optional[str] = None
    args: List[str] = None  # extra argv items, already tokenized

    def argv_prefix(self) -> List[str]:
        argv: List[str] = ["ssh"]
        if self.key_path:
            argv += ["-i", self.key_path]
        if self.args:
            argv += list(self.args)
        return argv


def ssh_exec(target: SshTarget, cmd: str, ssh_cfg: SshConfig, timeout_s: float = 10.0) -> Tuple[int, str, str]:
    argv = ssh_cfg.argv_prefix() + [target.addr, cmd]
    p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_s)
    return p.returncode, p.stdout, p.stderr
