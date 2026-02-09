#!/usr/bin/env python3
import argparse
import subprocess
import sys

def run(cmd: list[str]) -> None:
    # We do want to see errors when iterating
    subprocess.run(cmd, check=True)

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface", default="eth2")
    ap.add_argument("--link-mbit", type=int, default=200)
    args = ap.parse_args()

    iface = args.iface
    rate = f"{args.link_mbit}mbit"

    # Clear any existing root qdisc (ignore errors)
    subprocess.run(["tc", "qdisc", "del", "dev", iface, "root"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Root HTB. Default points to our only class (1:10).
    run(["tc", "qdisc", "add", "dev", iface, "root", "handle", "1:", "htb", "default", "10"])

    # Single class at link rate (cap-only baseline).
    run(["tc", "class", "add", "dev", iface, "parent", "1:", "classid", "1:10",
     "htb", "rate", rate, "ceil", rate, "burst", "64k", "cburst", "64k"])

    # Attach fq_codel (matches your QoS per-class leaf qdiscs more closely than TBF baseline).
    run(["tc", "qdisc", "add", "dev", iface, "parent", "1:10", "handle", "10:",
         "fq_codel", "target", "20ms", "interval", "200ms", "limit", "20000"])

    print(f"[baseline_htb] applied cap-only baseline on {iface}: {rate} (HTB + fq_codel)")

if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        print(f"[baseline_htb] tc failed: {e}", file=sys.stderr)
        sys.exit(2)
