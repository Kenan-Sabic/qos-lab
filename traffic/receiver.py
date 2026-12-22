import argparse
import json
import os
import socket
import struct
import time
import random

from profiles import PROFILES

HDR_FMT = "!IIQ"  # flow_id (u32), seq (u32), send_ts_ns (u64)
HDR_LEN = struct.calcsize(HDR_FMT)
L3_OVERHEAD_BYTES = 28

class FlowStats:
    def __init__(self, flow_id: int, klass: str):
        self.flow_id = flow_id
        self.klass = klass
        self.first_ts = None
        self.last_ts = None
        self.bytes = 0
        self.pkts = 0
        self.expected_seq = None
        self.lost = 0
        self.prev_transit = None
        self.jitter = 0.0  # seconds
        self.max_seq = -1
        self.reordered = 0
        # --- One-way delay (OWD) tracking (requires NTP sync) ---
        self.owd_count = 0
        self.owd_sum_s = 0.0
        self.owd_min_s = float("inf")
        self.owd_max_s = 0.0
        self.owd_sum_sq_s2 = 0.0  # for stddev
        self.owd_neg_samples = 0  # diagnostics: negative OWD indicates clock skew
        # --- OWD reservoir for percentiles ---
        self.owd_reservoir = []          # stores OWD samples in seconds
        self.owd_reservoir_max = 2048    # tune: 512/1024/2048 are all fine
        self.owd_seen_total = 0          # total non-negative OWD samples observed

    def update(self, seq: int, send_ts_ns: int, pkt_len: int, arrival_ts: float):
        if self.first_ts is None:
            self.first_ts = arrival_ts
        self.last_ts = arrival_ts

        self.bytes += pkt_len
        self.pkts += 1

        # Loss estimate (best effort; ignores reordering)
        if self.expected_seq is None:
            self.expected_seq = seq + 1
        else:
            if seq >= self.expected_seq:
                self.lost += (seq - self.expected_seq)
                self.expected_seq = seq + 1

         # Jitter estimator (RFC3550-style). One-way delay meaningful once clocks synced.
        send_ts = send_ts_ns / 1e9
        transit = arrival_ts - send_ts

        # --- OWD tracking ---
        # Negative transit can happen with slight clock skew; count it but don't include in stats.
        if transit < 0:
            self.owd_neg_samples += 1
        else:
            self.owd_count += 1
            self.owd_sum_s += transit
            self.owd_sum_sq_s2 += transit * transit
            if transit < self.owd_min_s:
                self.owd_min_s = transit
            if transit > self.owd_max_s:
                self.owd_max_s = transit

        if self.prev_transit is not None:
            d = abs(transit - self.prev_transit)
            self.jitter += (d - self.jitter) / 16.0
        self.prev_transit = transit
        # --- reservoir sampling for percentiles ---
        self.owd_seen_total += 1
        if len(self.owd_reservoir) < self.owd_reservoir_max:
            self.owd_reservoir.append(transit)
        else:
            j = random.randrange(self.owd_seen_total)
            if j < self.owd_reservoir_max:
                self.owd_reservoir[j] = transit

    def snapshot(self):
        if self.first_ts is None or self.last_ts is None or self.last_ts <= self.first_ts:
            dur = 0.0
        else:
            dur = self.last_ts - self.first_ts

        payload_bps = (self.bytes * 8 / dur) if dur > 0 else 0.0
        wire_bytes_est = self.bytes + (self.pkts * L3_OVERHEAD_BYTES)
        wire_bps_est = (wire_bytes_est * 8 / dur) if dur > 0 else 0.0

        loss_pct = (100.0 * self.lost / (self.lost + self.pkts)) if (self.lost + self.pkts) > 0 else 0.0

                # --- OWD summary (ms) ---
        if self.owd_count > 0:
            owd_avg_ms = (self.owd_sum_s / self.owd_count) * 1000.0
            owd_min_ms = (self.owd_min_s * 1000.0) if self.owd_min_s != float("inf") else 0.0
            owd_max_ms = self.owd_max_s * 1000.0
        else:
            owd_avg_ms = 0.0
            owd_min_ms = 0.0
            owd_max_ms = 0.0

        if self.owd_count > 1:
            mean_s = self.owd_sum_s / self.owd_count
            var_s2 = max(0.0, (self.owd_sum_sq_s2 / self.owd_count) - (mean_s * mean_s))
            owd_std_ms = (var_s2 ** 0.5) * 1000.0
        else:
            owd_std_ms = 0.0

        def pct_from_reservoir(p: float) -> float:
            # p in [0,1], returns milliseconds
            if not self.owd_reservoir:
                return 0.0
            xs = sorted(self.owd_reservoir)
            k = int(round((len(xs) - 1) * p))
            k = max(0, min(k, len(xs) - 1))
            return xs[k] * 1000.0

        owd_p50_ms = pct_from_reservoir(0.50)
        owd_p95_ms = pct_from_reservoir(0.95)
        owd_p99_ms = pct_from_reservoir(0.99)

        return {
            "flow_id": int(self.flow_id),
            "class": str(self.klass),
            "pkts": int(self.pkts),
            "bytes": int(self.bytes),
            "duration_s": float(round(dur, 6)),
            "payload_bps": float(round(payload_bps, 2)),
            "wire_bps_est": float(round(wire_bps_est, 2)),
            "lost_pkts_est": int(self.lost),
            "loss_pct_est": float(round(loss_pct, 4)),
            "jitter_s_est": float(round(self.jitter, 6)),
            "first_ts": float(self.first_ts) if self.first_ts is not None else None,
            "last_ts": float(self.last_ts) if self.last_ts is not None else None,
            "max_seq_seen":int(self.max_seq),
            "reordered_pkts":int(self.reordered),
            "owd_avg_ms": float(round(owd_avg_ms, 3)),
            "owd_min_ms": float(round(owd_min_ms, 3)),
            "owd_max_ms": float(round(owd_max_ms, 3)),
            "owd_std_ms": float(round(owd_std_ms, 3)),
            "owd_samples": int(self.owd_count),
            "owd_neg_samples": int(self.owd_neg_samples),
            "owd_p50_ms": float(round(owd_p50_ms, 3)),
            "owd_p95_ms": float(round(owd_p95_ms, 3)),
            "owd_p99_ms": float(round(owd_p99_ms, 3)),
            "owd_reservoir_n": int(len(self.owd_reservoir)),
            "owd_seen_total": int(self.owd_seen_total),
         }


def bind_sockets(bind_ip: str, classes):
    socks = {}
    for c in classes:
        if c not in PROFILES:
            raise SystemExit(f"Unknown class '{c}'. Known: {list(PROFILES)}")
        port = PROFILES[c].dport
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((bind_ip, port))
        s.setblocking(False)
        socks[c] = s
    return socks


def safe_write_jsonl_line(fp, obj: dict):
    # Ensure no non-serializable types slip through
    line = json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
    fp.write(line + "\n")
    fp.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--classes", default="voip,video,bulk,be")
    ap.add_argument("--duration", type=float, default=0.0, help="0 = run forever")
    ap.add_argument("--out", default="./logs/receiver.jsonl")
    ap.add_argument("--report-interval", type=float, default=5.0, help="0 disables periodic snapshots")
    ap.add_argument("--truncate", action="store_true", help="truncate output file at start")
    args = ap.parse_args()

    classes = [c.strip() for c in args.classes.split(",") if c.strip()]
    socks = bind_sockets(args.bind, classes)

    out_dir = os.path.dirname(args.out) or "."
    os.makedirs(out_dir, exist_ok=True)
    if args.truncate:
        open(args.out, "w").close()

    flows = {}  # (klass, flow_id) -> FlowStats
    start = time.time()
    last_report = start
    seen_any = False

    ports = [PROFILES[c].dport for c in classes]
    print(f"[receiver] listening on {args.bind} classes={classes} ports={ports}")
    print(f"[receiver] writing JSONL to {args.out}")
    print("[receiver] Ctrl+C writes a final snapshot.")

    with open(args.out, "a", buffering=1) as f:
        try:
            while True:
                now = time.time()
                if args.duration > 0 and (now - start) >= args.duration:
                    break


                got = False
                for klass, s in socks.items():
                    try:
                        data, _addr = s.recvfrom(65535)
                    except BlockingIOError:
                        continue

                    got = True
                    if not seen_any:
                        print("[receiver] first packet received ✅")
                        seen_any = True

                    arrival = time.time()
                    if len(data) < HDR_LEN:
                        continue

                    flow_id, seq, send_ts_ns = struct.unpack(HDR_FMT, data[:HDR_LEN])
                    key = (klass, flow_id)
                    st = flows.get(key)
                    if st is None:
                        st = FlowStats(flow_id=int(flow_id), klass=klass)
                        flows[key] = st

                    st.update(seq=int(seq), send_ts_ns=int(send_ts_ns), pkt_len=len(data), arrival_ts=arrival)

                if args.report_interval > 0 and (now - last_report) >= args.report_interval:
                    ts = time.time()
                    for st in flows.values():
                        safe_write_jsonl_line(f, {"ts": ts, "type": "periodic", **st.snapshot()})
                    last_report = now

                if not got:
                    time.sleep(0.001)

        except KeyboardInterrupt:
            print("\n[receiver] interrupted. Writing final snapshot...")

        finally:
            ts = time.time()
            for st in flows.values():
                safe_write_jsonl_line(f, {"ts": ts, "type": "final", **st.snapshot()})
            print(f"[receiver] done. flows={len(flows)}")


if __name__ == "__main__":
    main()

