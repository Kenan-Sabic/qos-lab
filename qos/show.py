#!/usr/bin/env python3
import argparse
import json
import re
import subprocess
from typing import Dict, Any

NAME_BY_CLASSID = {
    "1:10": "voip",
    "1:20": "video",
    "1:30": "be",
    "1:40": "bulk",
}

SENT_RE = re.compile(
    r"Sent\s+(?P<bytes>\d+)\s+bytes\s+(?P<pkts>\d+)\s+pkt\s+\(dropped\s+(?P<dropped>\d+),\s+overlimits\s+(?P<overlimits>\d+)"
)

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface", default="eth2")
    args = ap.parse_args()

    out = subprocess.check_output(["tc", "-s", "class", "show", "dev", args.iface], text=True, errors="replace")
    lines = out.splitlines()

    classes: Dict[str, Any] = {}
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("class htb "):
            parts = line.split()
            classid = parts[2]
            name = NAME_BY_CLASSID.get(classid, classid)

            sent_line = lines[i + 1].strip() if i + 1 < len(lines) else ""
            m = SENT_RE.search(sent_line)
            if m:
                classes[name] = {
                    "classid": classid,
                    "bytes": int(m.group("bytes")),
                    "pkts": int(m.group("pkts")),
                    "dropped": int(m.group("dropped")),
                    "overlimits": int(m.group("overlimits")),
                }
            else:
                classes[name] = {"classid": classid, "raw": sent_line}
        i += 1

    print(json.dumps({"iface": args.iface, "classes": classes}, separators=(",", ":")))

if __name__ == "__main__":
    main()
