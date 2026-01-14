#!/usr/bin/env python3
import argparse, json, os
from collections import defaultdict

# ---------------- receiver side ----------------

def find_receiver_jsonl(run_dir: str) -> str:
    p = os.path.join(run_dir, "host2_logs", "receiver.jsonl")
    if os.path.exists(p):
        return p
    for root, _, files in os.walk(run_dir):
        if "receiver.jsonl" in files:
            return os.path.join(root, "receiver.jsonl")
    raise FileNotFoundError(f"receiver.jsonl not found under {run_dir}")

def load_latest_per_flow(path: str):
    last_periodic = {}
    finals = {}
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            fid = r.get("flow_id")
            if fid is None:
                continue
            t = r.get("type")
            if t == "final":
                finals[fid] = r
            elif t == "periodic":
                prev = last_periodic.get(fid)
                if prev is None or r.get("ts", 0) >= prev.get("ts", 0):
                    last_periodic[fid] = r

    if finals:
        return list(finals.values()), "final"
    if last_periodic:
        return list(last_periodic.values()), "periodic(last)"
    return [], "none"

def agg_by_class(rows):
    byc = defaultdict(list)
    for r in rows:
        byc[r.get("class", "unknown")].append(r)

    out = {}
    for cls, items in byc.items():
        flows = len(items)
        pkts = sum(int(x.get("pkts", 0)) for x in items)
        lost = sum(int(x.get("lost_pkts_est", 0)) for x in items)

        payload_bps = sum(float(x.get("payload_bps", 0.0)) for x in items)
        wire_bps = sum(float(x.get("wire_bps_est", 0.0)) for x in items)

        if payload_bps <= 0:
            total_bytes = sum(int(x.get("bytes", 0)) for x in items)
            duration_s = max((float(x.get("duration_s", 0.0)) for x in items), default=0.0)
            payload_bps = (total_bytes * 8 / duration_s) if duration_s > 0 else 0.0
            wire_bps = payload_bps

        loss_pct = (100.0 * lost / (pkts + lost)) if (pkts + lost) > 0 else 0.0
        jitter_ms = (sum(float(x.get("jitter_s_est", 0.0)) for x in items) / max(flows, 1)) * 1000.0

        out[cls] = {
            "flows": flows,
            "payload_bps": payload_bps,
            "wire_bps": wire_bps,
            "loss_pct": loss_pct,
            "lost_pkts": lost,
            "jitter_ms": jitter_ms,
        }
    return out

def summarize_receiver(run_dir: str):
    rx = find_receiver_jsonl(run_dir)
    rows, used = load_latest_per_flow(rx)
    if not rows:
        raise SystemExit(f"No records in {rx}")
    return agg_by_class(rows), used, rx

# ---------------- router side ----------------

def find_dist_snapshot(run_dir: str, dist: str):
    fname = f"{dist}_qos_eth2.json"
    p = os.path.join(run_dir, fname)
    if os.path.exists(p):
        return p
    for root, _, files in os.walk(run_dir):
        if fname in files:
            return os.path.join(root, fname)
    return None

def load_router_snapshot(path: str):
    with open(path, "r") as f:
        return json.load(f)

def agg_router_classes(snapshot: dict) -> dict:
    mode = snapshot.get("mode", "")
    classes = snapshot.get("classes", {}) or {}

    def add(dst, k, v):
        d = dst.setdefault(k, {"bytes":0,"pkts":0,"dropped":0,"overlimits":0})
        d["bytes"] += int(v.get("bytes", 0))
        d["pkts"] += int(v.get("pkts", 0))
        d["dropped"] += int(v.get("dropped", 0))
        d["overlimits"] += int(v.get("overlimits", 0))

    out = {}

    if mode == "qos":
        for k, v in classes.items():
            if k in ("voip", "video", "be", "bulk", "1:1"):
                add(out, k, v)
        return out

    total = {"bytes":0,"pkts":0,"dropped":0,"overlimits":0}
    for k, v in classes.items():
        if not k.startswith("class_"):
            continue
        if sum(int(v.get(x,0)) for x in ("bytes","pkts","dropped","overlimits")) == 0:
            continue
        add({"baseline_total": total}, "baseline_total", v)

    if any(total.values()):
        out["baseline_total"] = total

    return out

# ---------------- formatting ----------------

def fmt_delta(a: float, b: float) -> str:
    d = b - a
    return f"{'+' if d>=0 else ''}{d:.3f}"

# ---------------- main ----------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("baseline_run_dir")
    ap.add_argument("qos_run_dir")
    ap.add_argument("--router", action="store_true", help="Compare router stats too")
    ap.add_argument("--dist", default="dist1", help="Which dist router (default: dist1)")
    args = ap.parse_args()

    bdir = args.baseline_run_dir.rstrip("/")
    qdir = args.qos_run_dir.rstrip("/")

    base, base_used, base_rx = summarize_receiver(bdir)
    qos, qos_used, qos_rx = summarize_receiver(qdir)

    classes = sorted(set(base.keys()) | set(qos.keys()))

    print(f"\nBaseline: {bdir} ({base_used})")
    print(f"  log: {base_rx}")
    print(f"QoS:      {qdir} ({qos_used})")
    print(f"  log: {qos_rx}\n")

    print(f"{'class':<8} {'base_Mbps':>10} {'qos_Mbps':>10} {'ΔMbps':>8} "
          f"{'base_loss%':>10} {'qos_loss%':>10} {'Δloss%':>8} "
          f"{'base_jit(ms)':>12} {'qos_jit(ms)':>12} {'Δjit(ms)':>9}")

    for cls in classes:
        b = base.get(cls, {})
        q = qos.get(cls, {})

        b_m = b.get("payload_bps",0)/1e6
        q_m = q.get("payload_bps",0)/1e6

        print(
            f"{cls:<8} "
            f"{b_m:>10.3f} {q_m:>10.3f} {fmt_delta(b_m,q_m):>8} "
            f"{b.get('loss_pct',0):>10.3f} {q.get('loss_pct',0):>10.3f} "
            f"{fmt_delta(b.get('loss_pct',0),q.get('loss_pct',0)):>8} "
            f"{b.get('jitter_ms',0):>12.3f} {q.get('jitter_ms',0):>12.3f} "
            f"{fmt_delta(b.get('jitter_ms',0),q.get('jitter_ms',0)):>9}"
        )

    if not args.router:
        return

    print(f"\nRouter snapshot comparison ({args.dist}):")

    bpath = find_dist_snapshot(bdir, args.dist)
    qpath = find_dist_snapshot(qdir, args.dist)

    if not bpath or not qpath:
        print("  snapshot missing:")
        print("  baseline:", bpath)
        print("  qos:", qpath)
        return

    bs = agg_router_classes(load_router_snapshot(bpath))
    qs = agg_router_classes(load_router_snapshot(qpath))

    keys = sorted(set(bs)|set(qs))

    print(f"{'class':<14} {'base_drop':>10} {'qos_drop':>10} {'Δdrop':>9} "
          f"{'base_ovl':>10} {'qos_ovl':>10} {'Δovl':>9} "
          f"{'base_MB':>10} {'qos_MB':>10}")

    for k in keys:
        b = bs.get(k,{})
        q = qs.get(k,{})

        print(
            f"{k:<14} "
            f"{int(b.get('dropped',0)):>10} {int(q.get('dropped',0)):>10} "
            f"{fmt_delta(b.get('dropped',0),q.get('dropped',0)):>9} "
            f"{int(b.get('overlimits',0)):>10} {int(q.get('overlimits',0)):>10} "
            f"{fmt_delta(b.get('overlimits',0),q.get('overlimits',0)):>9} "
            f"{b.get('bytes',0)/(1024*1024):>10.1f} {q.get('bytes',0)/(1024*1024):>10.1f}"
        )

if __name__ == "__main__":
    main()
