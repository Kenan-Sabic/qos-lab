#!/usr/bin/env python3
import argparse
import subprocess

def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iface", default="eth2")
    args = ap.parse_args()

    run(["tc", "qdisc", "del", "dev", args.iface, "root"])
    print(f"[clear] cleared QoS on {args.iface}")

if __name__ == "__main__":
    main()
