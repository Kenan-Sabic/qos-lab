#!/usr/bin/env python3
import argparse
import subprocess

def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface", default="eth2")
    args = ap.parse_args()

    run(["tc", "qdisc", "replace", "dev", args.iface, "root", "tbf" ,"rate", "200mbit", "burst", "256kb", "latency", "50ms"])
    print(f"[apply] applied baseline cap {args.iface}")

if __name__ == "__main__":
    main()
