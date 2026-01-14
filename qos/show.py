#!/usr/bin/env python3
import argparse, json, subprocess, sys, re

QOS_MAP = {
    "1:10": "voip",
    "1:20": "video",
    "1:30": "be",
    "1:40": "bulk",
}

RE_CLASS = re.compile(r"^class\s+\S+\s+(\S+)\s+.*$")
RE_SENT  = re.compile(r"^\s*Sent\s+(\d+)\s+bytes\s+(\d+)\s+pkt\s+\(dropped\s+(\d+),\s+overlimits\s+(\d+)")
RE_DROPPED_ALT = re.compile(r"^\s*\(dropped\s+(\d+),\s+overlimits\s+(\d+)")  # just in case

def run(cmd: list[str]):
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr

def try_tc_json(args_iface: str):
    rc, out, err = run(["tc", "-j", "-s", "class", "show", "dev", args_iface])
    if rc != 0:
        return None, f"tc -j failed rc={rc}: {err.strip()}"
    if not out.strip():
        return None, "tc -j returned empty output"
    try:
        return json.loads(out), ""
    except json.JSONDecodeError as e:
        return None, f"json decode failed: {e}"

def parse_tc_text(args_iface: str):
    rc, out, err = run(["tc", "-s", "class", "show", "dev", args_iface])
    if rc != 0:
        return None, f"tc text failed rc={rc}: {err.strip()}"

    classes = {}
    current = None

    for line in out.splitlines():
        m = RE_CLASS.match(line)
        if m:
            current = m.group(1)
            classes[current] = {"classid": current, "bytes": 0, "pkts": 0, "dropped": 0, "overlimits": 0}
            continue

        if current:
            m2 = RE_SENT.match(line)
            if m2:
                classes[current]["bytes"] = int(m2.group(1))
                classes[current]["pkts"] = int(m2.group(2))
                classes[current]["dropped"] = int(m2.group(3))
                classes[current]["overlimits"] = int(m2.group(4))
                continue

    return classes, ""

def get_qdisc_kind(args_iface: str):
    rc, out, err = run(["tc", "qdisc", "show", "dev", args_iface])
    if rc != 0:
        return {"error": err.strip()}
    # example: "qdisc htb 1: root ..."
    parts = out.strip().split()
    kind = parts[1] if len(parts) >= 2 else ""
    return {"kind": kind, "raw": out.strip()}

def label_classes(classes: dict):
    seen_ids = set(classes.keys())
    qos_ids = set(QOS_MAP.keys())
    is_qos_mode = qos_ids.issubset(seen_ids)

    labeled = {}
    if is_qos_mode:
        for cid, st in classes.items():
            labeled[QOS_MAP.get(cid, cid)] = st
        mode = "qos"
    else:
        for cid, st in classes.items():
            labeled[f"class_{cid}"] = st
        mode = "baseline"
    return mode, labeled

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface", default="eth2")
    ap.add_argument("--debug", action="store_true", help="Include raw tc outputs for troubleshooting")
    args = ap.parse_args()

    iface = args.iface

    qdisc = get_qdisc_kind(iface)

    # 1) Try JSON
    data, jerr = try_tc_json(iface)
    raw_json = None

    if data is not None:
        # Convert JSON list into class dict like {classid: stats}
        classes = {}
        for item in data:
            cid = item.get("classid")
            if not cid:
                continue
            stats = item.get("stats", {}) or {}
            classes[cid] = {
                "classid": cid,
                "bytes": int(stats.get("bytes", 0)),
                "pkts": int(stats.get("packets", 0)),
                "dropped": int(stats.get("drops", 0)),
                "overlimits": int(stats.get("overlimits", 0)),
            }
        mode, labeled = label_classes(classes)

        out = {"iface": iface, "mode": mode, "qdisc": qdisc, "classes": labeled}
        if args.debug:
            out["debug"] = {"json_error": jerr}
        print(json.dumps(out))
        return

    # 2) Fall back to text parsing
    classes, terr = parse_tc_text(iface)
    if classes is None:
        out = {"iface": iface, "error": f"{jerr}; {terr}", "qdisc": qdisc, "classes": {}}
        if args.debug:
            rc1, o1, e1 = run(["tc", "-j", "-s", "class", "show", "dev", iface])
            rc2, o2, e2 = run(["tc", "-s", "class", "show", "dev", iface])
            out["debug"] = {
                "tc_j_rc": rc1, "tc_j_out": o1, "tc_j_err": e1,
                "tc_txt_rc": rc2, "tc_txt_out": o2, "tc_txt_err": e2,
                "json_error": jerr,
                "text_error": terr,
            }
        print(json.dumps(out))
        return

    mode, labeled = label_classes(classes)
    out = {"iface": iface, "mode": mode, "qdisc": qdisc, "classes": labeled}
    if args.debug:
        out["debug"] = {"json_error": jerr, "text_error": terr}
    print(json.dumps(out))

if __name__ == "__main__":
    main()
