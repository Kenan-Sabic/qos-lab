#!/usr/bin/env python3
import argparse, json, os
from collections import defaultdict
import math

# If you want wire rate estimation at analysis time, define this
# to match the receiver's L3_OVERHEAD_BYTES (or just set 0 to disable).
L3_OVERHEAD_BYTES = 28  # typical IPv4+UDP overhead (no L2). adjust if your receiver uses a different value.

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
                # # keep the latest by timestamp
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

        # ---- Class window (Option B) ----
        # Use min(first_ts) and max(last_ts) across flows in this class.
        first_ts_vals = [float(r["first_ts"]) for r in items if r.get("first_ts") is not None]
        last_ts_vals  = [float(r["last_ts"])  for r in items if r.get("last_ts")  is not None]

        if first_ts_vals and last_ts_vals:
            class_first_ts = min(first_ts_vals)
            class_last_ts = max(last_ts_vals)
            class_dur = max(0.0, class_last_ts - class_first_ts)
        else:
            class_first_ts = None
            class_last_ts = None
            # Fallback if timestamps missing: use max(duration_s) like you did before
            class_dur = max((float(r.get("duration_s", 0.0)) for r in items), default=0.0)

        # Throughput computed from total bytes / class duration
        payload_bps = (total_bytes * 8 / class_dur) if class_dur > 0 else 0.0

        # Wire estimate: payload + per-packet overhead (must match how receiver estimated it)
        wire_bytes_est = total_bytes + (total_pkts * L3_OVERHEAD_BYTES)
        wire_bps = (wire_bytes_est * 8 / class_dur) if class_dur > 0 else 0.0

        # ---- Loss % (unchanged) ----
        loss_pct = (100.0 * total_lost / (total_pkts + total_lost)) if (total_pkts + total_lost) > 0 else 0.0

        # ---- Jitter: mean of per-flow estimates (still a “summary of summaries”) ----
        jitter_s = sum(float(r.get("jitter_s_est", 0.0)) for r in items) / max(flows, 1)

        # ---- OWD aggregation (same as you had) ----
        owd_samples = sum(int(x.get("owd_samples", 0)) for x in items)
        owd_neg = sum(int(x.get("owd_neg_samples", 0)) for x in items)

        # weighted avg by samples (better than mean of means)
        owd_avg_ms = 0.0
        if owd_samples > 0:
            owd_avg_ms = (
                sum(float(x.get("owd_avg_ms", 0.0)) * int(x.get("owd_samples", 0)) for x in items)
                / owd_samples
            )

        # Percentiles aren't additive; max across flows is a robust summary
        owd_p50_ms = max((float(x.get("owd_p50_ms", 0.0)) for x in items), default=0.0)
        owd_p95_ms = max((float(x.get("owd_p95_ms", 0.0)) for x in items), default=0.0)
        owd_p99_ms = max((float(x.get("owd_p99_ms", 0.0)) for x in items), default=0.0)
        owd_std_ms = max((float(x.get("owd_std_ms", 0.0)) for x in items), default=0.0)

        # Keep your existing keys so main()/CSV don’t break.
        out[cls] = {
            "flows": flows,
            "bytes": total_bytes,
            "pkts": total_pkts,
            "lost_pkts_est": total_lost,
            "loss_pct_est": loss_pct,

            # Option B results (computed from bytes & class duration)
            "payload_bps_sum": payload_bps,
            "wire_bps_est_sum": wire_bps,
            "jitter_s_est_mean": jitter_s,

            # extra (useful for debugging / CSV later)
            "class_first_ts": class_first_ts,
            "class_last_ts": class_last_ts,
            "class_duration_s": class_dur,

            # OWD
            "owd_avg_ms": owd_avg_ms,
            "owd_std_ms": owd_std_ms,
            "owd_p50_ms": owd_p50_ms,
            "owd_p95_ms": owd_p95_ms,
            "owd_p99_ms": owd_p99_ms,
            "owd_samples": owd_samples,
            "owd_neg_samples": owd_neg,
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
    ap.add_argument("--csv-out", default="", help="Write per-class summary CSV to this path")
    args = ap.parse_args()

    run_dir = args.run_dir.rstrip("/")
    rx_path = find_receiver_jsonl(run_dir)

    rows, mode = load_latest_per_flow(rx_path)
    if not rows:
        raise SystemExit(f"No periodic or final records found in {rx_path}")

    summary = agg_by_class(rows)
    classes = sorted(summary.keys())

    csv_writer = None
    csv_file = None
    if args.csv_out:
        import csv, os
        os.makedirs(os.path.dirname(args.csv_out) or ".", exist_ok=True)
        csv_file = open(args.csv_out, "w", newline="")
        csv_writer = csv.DictWriter(csv_file, fieldnames=[
            "class","flows","payload_mbps","wire_mbps","loss_pct","lost_pkts","jitter_ms",
            "owd_avg_ms","owd_std_ms","owd_p50_ms","owd_p95_ms","owd_p99_ms",
            "owd_samples","owd_neg_samples"
        ])
        csv_writer.writeheader()

    print(f"Run: {run_dir}")
    print(f"Receiver log: {rx_path}")
    print(f"Records used: {mode}\n")
    print(f"{'class':<8} {'flows':>5} {'payload':>12} {'wire(est)':>12} "
          f"{'loss%':>8} {'lost_pkts':>10} {'jitter(ms)':>10} "
          f"{'owd_avg(ms)':>11} {'owd_p95(ms)':>11} {'owd_p99(ms)':>11}{'neg':>6}")

    for cls in classes:
        m = summary[cls]

        payload_mbps = m["payload_bps_sum"] / 1e6
        wire_mbps = m["wire_bps_est_sum"] / 1e6
        loss_pct = float(m["loss_pct_est"])
        lost_pkts = int(m["lost_pkts_est"])
        jitter_ms = float(m["jitter_s_est_mean"]) * 1000.0

        # console
        print(
            f"{cls:<8} {m['flows']:>5d} "
            f"{payload_mbps:>10.3f} Mbps {wire_mbps:>10.3f} Mbps "
            f"{loss_pct:>7.3f}% {lost_pkts:>8d} "
            f"{jitter_ms:>8.3f} "
            f"{m['owd_avg_ms']:>11.3f} {m['owd_p95_ms']:>11.3f} {m['owd_p99_ms']:>11.3f} "
            f"{m['owd_neg_samples']:>6d}"
        )

        # CSV
        if csv_writer:
            csv_writer.writerow({
                "class": cls,
                "flows": m["flows"],
                "payload_mbps": round(payload_mbps, 6),
                "wire_mbps": round(wire_mbps, 6),
                "loss_pct": round(loss_pct, 6),
                "lost_pkts": lost_pkts,
                "jitter_ms": round(jitter_ms, 6),
                "owd_avg_ms": round(m["owd_avg_ms"], 6),
                "owd_std_ms": round(m["owd_std_ms"], 6),
                "owd_p50_ms": round(m["owd_p50_ms"], 6),
                "owd_p95_ms": round(m["owd_p95_ms"], 6),
                "owd_p99_ms": round(m["owd_p99_ms"], 6),
                "owd_samples": m["owd_samples"],
                "owd_neg_samples": m["owd_neg_samples"],
            })

    if csv_file:
        csv_file.close()


    if args.out:
        with open(args.out, "w") as f:
            json.dump({"records_used": mode, "summary": summary}, f, indent=2)
        print(f"\nWrote: {args.out}")



if __name__ == "__main__":
    main()
