#!/usr/bin/env python3
import os, json, csv, glob
from collections import defaultdict

SUMMARY_DIRNAME = "_summary"

def read_json(path):
    with open(path, "r") as f:
        return json.load(f)

def iter_runs(results_root):
    for d in sorted(os.listdir(results_root)):
        if d.startswith(".") or d == SUMMARY_DIRNAME:
            continue
        run_dir = os.path.join(results_root, d)
        if os.path.isdir(run_dir):
            yield d, run_dir

def find_file(run_dir, rel):
    p = os.path.join(run_dir, rel)
    return p if os.path.exists(p) else None

def find_receiver_jsonl(run_dir):
    # prefer host2_logs then host1_logs then search
    for rel in ("host2_logs/receiver.jsonl", "host1_logs/receiver.jsonl"):
        p = find_file(run_dir, rel)
        if p:
            return p
    for root, _, files in os.walk(run_dir):
        if "receiver.jsonl" in files:
            return os.path.join(root, "receiver.jsonl")
    return None

def load_latest_per_flow(path):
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

        out[cls] = dict(
            flows=flows,
            payload_mbps=payload_bps/1e6,
            wire_mbps=wire_bps/1e6,
            loss_pct=loss_pct,
            lost_pkts=lost,
            jitter_ms=jitter_ms,
        )
    return out

def parse_dist_from_filename(fn):
    # dist1_qos_eth2.json -> dist1, eth2
    base = os.path.basename(fn)
    parts = base.split("_qos_")
    if len(parts) != 2:
        return None, None
    dist = parts[0]
    iface = parts[1].replace(".json", "")
    return dist, iface

def load_router_rows(run_id, run_dir):
    rows = []
    for fn in glob.glob(os.path.join(run_dir, "*_qos_*.json")):
        dist, iface = parse_dist_from_filename(fn)
        if not dist:
            continue
        snap = read_json(fn)
        mode = snap.get("mode", "")
        qdisc = (snap.get("qdisc") or {}).get("kind", "")
        classes = snap.get("classes") or {}
        for cname, st in classes.items():
            rows.append(dict(
                run_id=run_id,
                mode=mode,
                dist=dist,
                iface=iface,
                qdisc_kind=qdisc,
                class_name=cname,
                bytes=int(st.get("bytes", 0)),
                pkts=int(st.get("pkts", 0)),
                dropped=int(st.get("dropped", 0)),
                overlimits=int(st.get("overlimits", 0)),
            ))
    return rows

def main():
    results_root = os.path.join(os.getcwd(), "results")
    out_dir = os.path.join(results_root, SUMMARY_DIRNAME)
    os.makedirs(out_dir, exist_ok=True)

    runs_csv = os.path.join(out_dir, "runs.csv")
    flows_csv = os.path.join(out_dir, "flows.csv")
    router_csv = os.path.join(out_dir, "router.csv")

    runs_rows = []
    flow_rows = []
    router_rows = []

    for run_id, run_dir in iter_runs(results_root):
        meta_path = find_file(run_dir, "metadata.json")
        meta = read_json(meta_path) if meta_path else {}

        mode = meta.get("mode", meta.get("variant", ""))  # whatever you used
        scenario_name = meta.get("scenario_name", "")
        link_mbit = meta.get("link_mbit", meta.get("link_mbit", ""))
        git_sha = meta.get("git_commit", meta.get("git_sha", ""))
        dirty = meta.get("dirty", "")
        label = meta.get("label", "")
        notes = meta.get("notes", "")

        runs_rows.append(dict(
            run_id=run_id,
            mode=mode,
            scenario_name=scenario_name,
            link_mbit=link_mbit,
            git_sha=git_sha,
            dirty=dirty,
            label=label,
            notes=notes,
        ))

        rx = find_receiver_jsonl(run_dir)
        if rx:
            rows, used = load_latest_per_flow(rx)
            if rows:
                agg = agg_by_class(rows)
                for cls, s in agg.items():
                    flow_rows.append(dict(
                        run_id=run_id,
                        mode=mode,
                        class_name=cls,
                        flows=s["flows"],
                        payload_mbps=f"{s['payload_mbps']:.6f}",
                        wire_mbps=f"{s['wire_mbps']:.6f}",
                        loss_pct=f"{s['loss_pct']:.6f}",
                        lost_pkts=s["lost_pkts"],
                        jitter_ms=f"{s['jitter_ms']:.6f}",
                        records_used=used,
                    ))

        router_rows.extend(load_router_rows(run_id, run_dir))

    # Write CSVs (stable column order)
    def write_csv(path, rows, fieldnames):
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in fieldnames})

    write_csv(runs_csv, runs_rows, [
        "run_id","mode","scenario_name","link_mbit","git_sha","dirty","label","notes"
    ])
    write_csv(flows_csv, flow_rows, [
        "run_id","mode","class_name","flows","payload_mbps","wire_mbps","loss_pct","lost_pkts","jitter_ms","records_used"
    ])
    write_csv(router_csv, router_rows, [
        "run_id","mode","dist","iface","qdisc_kind","class_name","bytes","pkts","dropped","overlimits"
    ])

    print(f"Wrote:\n  {runs_csv}\n  {flows_csv}\n  {router_csv}")

if __name__ == "__main__":
    main()
