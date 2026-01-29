import argparse
import json
import os
import random
import socket
import struct
import threading
import time
from dataclasses import dataclass
from typing import Optional, List, Dict, Any, Tuple, Callable, Literal


from profiles import PROFILES, dscp_to_tos

HDR_FMT = "!IIQ"
HDR_LEN = struct.calcsize(HDR_FMT)
L3_OVERHEAD_BYTES = 28  # IPv4+UDP approx
RateFn = Callable[[float], float]  # t_rel_s -> pps
CatchupMode = Literal["none", "bounded"]

@dataclass
class BurstSpec:
    every_s: float
    for_s: float
    multiplier: float

def parse_burst(obj: Any) -> Optional[BurstSpec]:
    if not obj:
        return None

    # accept ms or s variants to be nice
    if "every_ms" in obj or "for_ms" in obj:
        every_s = float(obj.get("every_ms", 0.0)) / 1000.0
        for_s = float(obj.get("for_ms", 0.0)) / 1000.0
    else:
        every_s = float(obj.get("every_s", 0.0))
        for_s = float(obj.get("for_s", 0.0))

    mult = float(obj.get("multiplier", 1.0))
    if every_s <= 0 or for_s <= 0 or mult <= 0:
        return None
    if for_s >= every_s:
        return None

    return BurstSpec(every_s=every_s, for_s=for_s, multiplier=mult)


def burst_wrap(base: RateFn, burst: BurstSpec) -> RateFn:
    def f(t: float) -> float:
        pps = base(t)
        if pps <= 0:
            return 0.0
        phase = t % burst.every_s
        if phase < burst.for_s:
            return pps * burst.multiplier
        return pps
    return f

@dataclass
class RateStep:
    start_s: float
    end_s: float
    rate_bps: float


@dataclass
class FlowConfig:
    flow_id: int
    klass: str
    dst_ip: str
    dport: int
    payload_size: int
    duration_s: float
    start_offset_s: float = 0.0
    jitter_s: float = 0.0
    vbr: bool = False
    pps: Optional[float] = None
    rate_steps: Optional[List[RateStep]] = None
    burst: Optional["BurstSpec"] = None
    #catchup mode
    catchup: CatchupMode = "bounded"
    max_catchup_ms: float = 10.0      # if we're behind > this, resync schedule to now
    max_burst_pkts: int = 200         # safety cap: max packets sent in one loop iteration



def make_payload(flow_id: int, seq: int, payload_size: int) -> bytes:
    send_ts_ns = time.time_ns()
    header = struct.pack(HDR_FMT, flow_id, seq, send_ts_ns)
    pad_len = max(0, payload_size - len(header))
    return header + (b"\xaa" * pad_len)


def pps_from_rate(rate_bps: float, payload_size: int) -> float:
    pkt_bits = (payload_size + L3_OVERHEAD_BYTES) * 8
    return rate_bps / pkt_bits if pkt_bits > 0 else 0.0


def parse_rate_schedule(obj: Any) -> List[RateStep]:
    steps = [RateStep(float(s["start_s"]), float(s["end_s"]), float(s["rate_bps"])) for s in obj]
    steps.sort(key=lambda s: s.start_s)
    return steps


def current_pps_from_steps(steps: List[RateStep], t_rel: float, payload_size: int) -> float:
    for s in steps:
        if s.start_s <= t_rel < s.end_s:
            return pps_from_rate(s.rate_bps, payload_size)
    return 0.0


def safe_append_jsonl(path: str, obj: dict):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", buffering=1) as f:
        f.write(json.dumps(obj, separators=(",", ":")) + "\n")



def flow_sender(cfg: FlowConfig, out_path: str, stats_interval: float = 0.0):
    time.sleep(max(0.0, cfg.start_offset_s))

    tos = dscp_to_tos(PROFILES[cfg.klass].dscp)

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, tos)
    dst = (cfg.dst_ip, cfg.dport)

    start_mono = time.monotonic()
    end_mono = start_mono + cfg.duration_s
    next_send = start_mono

    seq = 0
    sent_pkts = 0
    sent_bytes_est = 0

    last_stats_t = start_mono
    last_stats_pkts = 0
    last_stats_bytes = 0

    base_rate_fn = compile_rate_fn(cfg)
    rate_fn = burst_wrap(base_rate_fn, cfg.burst) if cfg.burst is not None else base_rate_fn

    max_catchup_s = max(0.0, cfg.max_catchup_ms / 1000.0)
    max_burst_pkts_cfg = max(1, int(cfg.max_burst_pkts))

    def send_one(now_wall: float):
        nonlocal seq, sent_pkts, sent_bytes_est
        payload = make_payload(cfg.flow_id, seq, cfg.payload_size)
        s.sendto(payload, dst)
        sent_pkts += 1
        sent_bytes_est += len(payload) + L3_OVERHEAD_BYTES
        seq += 1

    while True:
        now = time.monotonic()
        if now >= end_mono:
            break

        # wait until scheduled time
        if now < next_send:
            time.sleep(min(0.001, next_send - now))
            continue

        # too far behind? resync (bounded catch-up behavior)
        behind = now - next_send
        if cfg.catchup == "none":
            # original behavior: drop backlog
            next_send = now
        elif behind > max_catchup_s:
            # we fell behind too far: reset schedule, don't try to catch up
            next_send = now

        # dynamic cap: how many pkts could accumulate over max_catchup window
        dyn_cap = int(pps_now * max_catchup_s) + 5
        burst_cap = max(1, min(max_burst_pkts_cfg, dyn_cap))

        if sent_this_loop >= burst_cap:
            next_send = now2
            break

        # send loop (bounded catch-up)
        sent_this_loop = 0
        while True:
            now2 = time.monotonic()
            if now2 >= end_mono:
                break
            if now2 < next_send:
                break
            if sent_this_loop >= max_burst_pkts:
                # safety cap: avoid runaway if rate_fn gets insane
                next_send = now2
                break

            t_rel = now2 - start_mono
            pps_now = rate_fn(t_rel)
            if pps_now <= 0.0:
                # no sending right now; push schedule slightly forward
                next_send = now2 + 0.01
                break

            interval = 1.0 / pps_now

            # apply VBR/jitter to interval
            eff_interval = interval
            if cfg.vbr and interval > 0:
                eff_interval *= random.uniform(0.8, 1.2)
            if cfg.jitter_s > 0:
                eff_interval += random.uniform(-cfg.jitter_s, cfg.jitter_s)
                if eff_interval < 0.0:
                    eff_interval = 0.0

            send_one(time.time())
            sent_this_loop += 1

            # advance schedule
            next_send += eff_interval

            if cfg.catchup == "none":
                # never send more than 1 per outer loop
                break

        # ---- periodic stats ----
        if stats_interval > 0 and (now - last_stats_t) >= stats_interval:
            dt = now - last_stats_t
            dp = sent_pkts - last_stats_pkts
            db = sent_bytes_est - last_stats_bytes

            bps = (db * 8) / dt if dt > 0 else 0.0
            pps = dp / dt if dt > 0 else 0.0

            safe_append_jsonl(out_path, {
                "ts": time.time(),
                "type": "sender_stats",
                "flow_id": cfg.flow_id,
                "class": cfg.klass,
                "send_pps_est": round(pps, 2),
                "send_bps_est": round(bps, 2),
            })

            last_stats_t = now
            last_stats_pkts = sent_pkts
            last_stats_bytes = sent_bytes_est

    s.close()

    safe_append_jsonl(out_path, {
        "ts": time.time(),
        "type": "flow_done",
        "flow_id": cfg.flow_id,
        "class": cfg.klass,
        "sent_pkts": sent_pkts,
        "sent_bytes_est": sent_bytes_est,
    })





def parse_scenario(path: str) -> Dict[str, Any]:
    with open(path, "r") as f:
        return json.load(f)


def build_flow_configs(scenario: Dict[str, Any]) -> Tuple[str, List[FlowConfig]]:
    dst_ip = scenario["dst_ip"]
    duration_s_default = float(scenario.get("duration_s", 30))
    flow_id = int(scenario.get("flow_id_start", 1))

    flows_cfg: List[FlowConfig] = []

    for blk in scenario["flows"]:
        klass = blk["class"]
        if klass not in PROFILES:
            raise SystemExit(f"Unknown class '{klass}'. Known: {list(PROFILES)}")

        catchup = str(blk.get("catchup", "bounded"))
        if catchup not in ("none", "bounded"):
            raise SystemExit(f"Invalid catchup={catchup} (use none|bounded)")

        max_catchup_ms = float(blk.get("max_catchup_ms", 10.0))
        max_burst_pkts = int(blk.get("max_burst_pkts", 200))


        prof = PROFILES[klass]
        count = int(blk.get("count", 1))

        payload_size = int(blk.get("payload_size", prof.payload_size))
        dport = int(blk.get("dport", prof.dport))
        start_offset_s = float(blk.get("start_offset_s", 0.0))
        duration_s = float(blk.get("duration_s", duration_s_default))
        jitter_s = float(blk.get("jitter_s", 0.0))
        vbr = bool(blk.get("vbr", False))

        burst = parse_burst(blk.get("burst"))

        rate_steps: Optional[List[RateStep]] = None
        pps_val: Optional[float] = None

        if "rate_schedule" in blk:
            rate_steps = parse_rate_schedule(blk["rate_schedule"])
        else:
            if "rate_bps_each" in blk:
                per_flow_rate = float(blk["rate_bps_each"])
                pps_val = pps_from_rate(per_flow_rate, payload_size)
            elif "rate_bps" in blk:
                total_rate = float(blk["rate_bps"])
                per_flow_rate = total_rate / max(1, count)
                pps_val = pps_from_rate(per_flow_rate, payload_size)
            elif "pps" in blk:
                pps_val = float(blk["pps"])
            else:
                raise SystemExit(f"Flow missing rate definition: {blk}")

        for _ in range(count):
            flows_cfg.append(
                FlowConfig(
                    flow_id=flow_id,
                    klass=klass,
                    dst_ip=dst_ip,
                    dport=dport,
                    payload_size=payload_size,
                    duration_s=duration_s,
                    start_offset_s=start_offset_s,
                    jitter_s=jitter_s,
                    vbr=vbr,
                    pps=pps_val,
                    rate_steps=rate_steps,
                    burst=burst,
                    catchup=catchup,
                    max_catchup_ms=max_catchup_ms,
                    max_burst_pkts=max_burst_pkts,
                )
            )
            flow_id += 1

    return dst_ip, flows_cfg

def compile_rate_fn(cfg: FlowConfig) -> RateFn:
    """
    Returns a function f(t_rel_s)->pps for this flow.
    Uses cfg.rate_steps if present, else cfg.pps.
    """
    if cfg.rate_steps is not None:
        steps = cfg.rate_steps
        payload_size = cfg.payload_size

        def f(t: float) -> float:
            return current_pps_from_steps(steps, t, payload_size)

        return f

    pps = float(cfg.pps or 0.0)
    return lambda _t: pps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--out", default="./logs/sender.jsonl")
    ap.add_argument("--stats-interval", type=float, default=1.0, help="seconds; 0 disables per-flow sender stats")
    args = ap.parse_args()
    
    scenario = parse_scenario(args.scenario)
    seed = int(scenario.get("seed", 12345))
    random.seed(seed)

    dst_ip, flows_cfg = build_flow_configs(scenario)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)

    print(f"[sender] dst={dst_ip} flows={len(flows_cfg)} out={args.out}")

    for cfg in flows_cfg:
        if cfg.rate_steps:
            first = cfg.rate_steps[0]
            pps0 = pps_from_rate(first.rate_bps, cfg.payload_size)
            print(f"  flow {cfg.flow_id} class={cfg.klass} schedule first={first.rate_bps:.0f}bps => ~{pps0:.1f}pps payload={cfg.payload_size}")
        else:
            print(f"  flow {cfg.flow_id} class={cfg.klass} ~{(cfg.pps or 0):.1f}pps payload={cfg.payload_size}")

    threads = []
    for cfg in flows_cfg:
        t = threading.Thread(target=flow_sender, args=(cfg, args.out, args.stats_interval), daemon=True)
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    print("[sender] done.")

if __name__ == "__main__":
    main()

