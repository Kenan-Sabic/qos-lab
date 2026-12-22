#!/usr/bin/env python3
import argparse
import json
import subprocess
from typing import Any

BURST = "64k"
CBURST = "64k"

CLASS_IDS = {
    "voip": "1:10",
    "video": "1:20",
    "be": "1:30",
    "bulk": "1:40",
}

LEAF_HANDLES = {
    "voip": "10:",
    "video": "20:",
    "be": "30:",
    "bulk": "40:",
}

# DS field byte = DSCP<<2, ECN=0
DSCP_TO_DSFIELD = {
    "ef": 0xB8,    # 46<<2
    "af41": 0x88,  # 34<<2
    "cs1": 0x20,   # 8<<2
    "cs0": 0x00,   # 0<<2
}

def sh(cmd: list[str], check: bool = True) -> None:
    subprocess.run(cmd, check=check)

def tc_del_root(iface: str) -> None:
    subprocess.run(
        ["tc", "qdisc", "del", "dev", iface, "root"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

def must_int(x: Any, name: str) -> int:
    try:
        return int(x)
    except Exception as e:
        raise SystemExit(f"Invalid int for {name}: {x!r} ({e})")

def dsfield_from_name(name: str) -> int:
    name = (name or "cs0").lower()
    if name.startswith("0x"):
        return int(name, 16)
    if name.isdigit():
        v = int(name)
        if 0 <= v <= 255:
            return v
    return DSCP_TO_DSFIELD.get(name, 0x00)

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("policy", help="Path to policy.json")
    ap.add_argument("--dry-run", action="store_true", help="Print commands only")
    args = ap.parse_args()

    with open(args.policy, "r") as f:
        pol = json.load(f)

    iface = pol.get("iface", "eth2")
    link_mbit = must_int(pol.get("link_mbit", 200), "link_mbit")
    classes = pol.get("classes", {})

    def cls(name: str, dmin: int, dceil: int, dprio: int, ddscp: str):
        c = classes.get(name, {})
        return {
            "min": must_int(c.get("min_mbit", dmin), f"{name}.min_mbit"),
            "ceil": must_int(c.get("ceil_mbit", dceil), f"{name}.ceil_mbit"),
            "prio": must_int(c.get("prio", dprio), f"{name}.prio"),
            "dsfield": dsfield_from_name(c.get("dscp", ddscp)),
        }

    plan = {
        "voip":  cls("voip", 10, link_mbit, 0, "ef"),
        "video": cls("video", 80, link_mbit, 1, "af41"),
        "be":    cls("be", 60, link_mbit, 2, "cs0"),
        "bulk":  cls("bulk", 10, link_mbit, 3, "cs1"),
    }

    cmds: list[list[str]] = []

    # Root HTB qdisc
    cmds.append(["tc", "qdisc", "add", "dev", iface, "root", "handle", "1:", "htb", "default", "30"])
    # Parent class
    cmds.append([
        "tc", "class", "add", "dev", iface, "parent", "1:", "classid", "1:1",
        "htb", "rate", f"{link_mbit}mbit", "ceil", f"{link_mbit}mbit",
        "burst", BURST, "cburst", CBURST
    ])

    # Child classes
    for name, cfg in plan.items():
        classid = CLASS_IDS[name]
        cmds.append([
            "tc", "class", "add", "dev", iface, "parent", "1:1", "classid", classid,
            "htb", "rate", f"{cfg['min']}mbit", "ceil", f"{cfg['ceil']}mbit",
            "prio", str(cfg["prio"]),
            "burst", BURST, "cburst", CBURST
        ])



    # Leaf qdiscs
    for name in plan:
        cmds.append([
            "tc", "qdisc", "add", "dev", iface, "parent", CLASS_IDS[name],
            "handle", LEAF_HANDLES[name],
            "fq_codel", "target", "20ms", "interval", "200ms", "limit", "20000"
        ])

    # DSCP filters: match ip dsfield VALUE 0xfc (mask ignores ECN)
    # Order: voip, video, be, bulk
    prio_order = [("voip", 10), ("video", 20), ("be", 30), ("bulk", 40)]
    for name, prio in prio_order:
        ds = plan[name]["dsfield"]
        cmds.append(["tc", "filter", "add", "dev", iface, "protocol", "ip", "parent", "1:",
                     "prio", str(prio), "u32", "match", "ip", "dsfield", hex(ds), "0xfc",
                     "flowid", CLASS_IDS[name]])

    print(f"[apply] iface={iface} link={link_mbit}mbit")
    for name, cfg in plan.items():
        print(f"[apply] {name:5s} min={cfg['min']} ceil={cfg['ceil']} prio={cfg['prio']} dsfield={hex(cfg['dsfield'])}")

    if args.dry_run:
        for c in cmds:
            print(" ".join(c))
        return

    # Delete existing QoS first
    tc_del_root(iface)

    # Apply new config
    for c in cmds:
        sh(c, check=True)

    print("[apply] done")

if __name__ == "__main__":
    main()
