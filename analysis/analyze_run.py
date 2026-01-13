#!/usr/bin/env python3
import argparse, json, os
from collections import defaultdict

def load_latest_per_flow(receiver_jsonl_path: str):
    """
    Returns one record per flow_id.
    Prefer type=='final' if present, else use the latest periodic record.
    """
    last_periodic = {}
    finals = {}

    with open(receiver_jsonl_path, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            fid = rec.get("flow_id")
            if fid is None:
                continue
            rtype = rec.get("type")
            if rtype == "final":
                finals[fid] = rec
            elif rtype == "periodic":
                # keep the latest by timestamp
                prev = last_periodic.get(fid)
                if prev is None or rec.get("ts", 0) >= prev.get("ts", 0):
                    last_periodic[fid] = rec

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
        total_bytes = sum(int(r.get("bytes", 0)) for r in items)
        total_pkts  = sum(int(r.get("pkts", 0)) for r in items)
        total_lost  = sum(int(r.get("lost_pkts_est", 0)) for r in items)

        # Prefer payload_bps/wire_bps_est if present (already computed per-flow)
        payload_bps = sum(float(r.get("payload_bps", 0.0)) for r in items)
        wire_bps    = sum(float(r.get("wire_bps_est", 0.0)) for r in items)

        # If those fields are missing, fall back to bytes/duration
        if payload_bps <= 0:
            duration_s = max((float(r.get("duration_s", 0.0)) for r in items), default=0.0)
            payload_bps = (total_bytes * 8 / duration_s) if duration_s > 0 else 0.0
            wire_bps = payload_bps

        loss_pct = (100.0 * total_lost / (total_pkts + total_lost)) if (total_pkts + total_lost) > 0 else 0.0
        jitter_s = sum(float(r.get("jitter_s_est", 0.0)) for r in items) / max(flows, 1)

        out[cls] = {
            "flows": flows,
            "bytes": total_bytes,
            "pkts": total_pkts,
            "lost_pkts_est": total_lost,
            "loss_pct_est": loss_pct,
            "payload_bps_sum": payload_bps,
            "wire_bps_est_sum": wire_bps,
            "jitter_s_est_mean": jitter_s,
        }
    return out

def fmt_bps(bps: float) -> str:
    if bps >= 1e9: return f"{bps/1e9:.3f} Gbps"
    if bps >= 1e6: return f"{bps/1e6:.3f} Mbps"
    if bps >= 1e3: return f"{bps/1e3:.3f} Kbps"
    return f"{bps:.1f} bps"

def find_receiver_jsonl(run_dir: str) -> str:
    # Common location created by your runner
    p = os.path.join(run_dir, "host2_logs", "receiver.jsonl")
    if os.path.exists(p):
        return p
    # Fallback search
    for root, _, files in os.walk(run_dir):
        if "receiver.jsonl" in files:
            return os.path.join(root, "receiver.jsonl")
    raise FileNotFoundError(f"receiver.jsonl not found under {run_dir}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", help="Path to results/<run_id>")
    ap.add_argument("--out", default="", help="Optional output json path")
    args = ap.parse_args()

    run_dir = args.run_dir.rstrip("/")
    rx_path = find_receiver_jsonl(run_dir)

    rows, mode = load_latest_per_flow(rx_path)
    if not rows:
        raise SystemExit(f"No periodic or final records found in {rx_path}")

    summary = agg_by_class(rows)

    print(f"Run: {run_dir}")
    print(f"Receiver log: {rx_path}")
    print(f"Records used: {mode}\n")

    print(f"{'class':<8} {'flows':>5} {'payload':>12} {'wire(est)':>12} {'loss%':>8} {'lost_pkts':>10} {'jitter(ms)':>10}")
    for cls in sorted(summary.keys()):
        s = summary[cls]
        print(
            f"{cls:<8} {s['flows']:>5} "
            f"{fmt_bps(s['payload_bps_sum']):>12} {fmt_bps(s['wire_bps_est_sum']):>12} "
            f"{s['loss_pct_est']:>7.3f}% {s['lost_pkts_est']:>10} {s['jitter_s_est_mean']*1000:>10.3f}"
        )

    if args.out:
        with open(args.out, "w") as f:
            json.dump({"records_used": mode, "summary": summary}, f, indent=2)
        print(f"\nWrote: {args.out}")

if __name__ == "__main__":
    main()
