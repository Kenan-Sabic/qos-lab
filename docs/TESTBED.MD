# Testbed

Reference description of the emulation testbed used for all experiments. Values recorded 2026-12-21 unless noted. Update this file (and the snapshot name) whenever any listed component changes.

## 1. Host machine

| Item | Value |
|---|---|
| CPU | AMD Ryzen 9 5950X, 1 socket, 16 cores / 32 threads |
| RAM | 32 GB DDR4 (31 GiB usable), 24 GiB swap |
| Storage | Debian + GNS3 on dedicated SSD; other disks hold Windows, CachyOS and backups |
| GPU | NVIDIA GTX 1660, driver 550.163.01 (not used by the lab) |
| OS | Debian 13.8 "trixie", kernel 6.12.122+deb13-amd64, XFCE on X11 |
| Virtualisation | KVM (AMD-V), all nodes run with `-enable-kvm`, clocksource `kvm-clock` in guests |

## 2. Emulation software

| Component | Version | Notes |
|---|---|---|
| GNS3 server / GUI | 3.0.6 / 3.0.6 | installed with `uv tool`, isolated Python 3.12.16 |
| QEMU | 10.0.13 (Debian 1:10.0.13+ds-0+deb13u1) | `/usr/bin/qemu-system-x86_64` |
| ubridge | 1.3.3 (git tag v1.3.3, built from source) | `/usr/local/bin`, cap_net_admin/cap_net_raw |
| Dynamips | 0.2.14 | used by built-in Ethernet switches |

GNS3 project: `adaptive-qos` (ID `90988806-a8dd-433f-bed2-e4e44c08d214`). Baseline snapshot: `<name>` (re-take after the PC chrony fix).

## 3. Node images

| Image | SHA-256 | Used by |
|---|---|---|
| frr-8.2.2.qcow2 | `849246350780c363ef3ae4473696691ec0addc994050aedf669c28f501378e85` | all routers (linked clones) |
| generic_alpine-3.21.2-x86_64-bios-cloudinit-r0.qcow2 | `655e2b3ba0957aa200094900fef02964cff46cfbcc63262dd00c9d6d37f372ff` | all hosts (linked clones) |

Node disks are qcow2 overlays on these base images. The base images must never be modified or moved.

## 4. Nodes

| Node (GNS3 name) | Role | vCPU | RAM | NICs | OS / kernel | Key software |
|---|---|---|---|---|---|---|
| core1 (Core-Router-1) | core router | 2 | 2048 MB | 8 × e1000 | Alpine 3.16.3 / 5.15.83-0-virt | FRR 8.2.2, iproute2 5.17.0, Python 3.10.14, iperf3 3.11 |
| dist1 (Dist-Router-1) | distribution router, **bottleneck** (eth2) | 2 | 2048 MB | 8 × e1000 | same as core1 | same as core1 |
| dist2 (Dist-Router-2) | distribution router, edge | 2 | 2048 MB | 8 × e1000 | same as core1 | same as core1 |
| host1 (Alpine-Host-1) | traffic sender | 2 | 2048 MB | 2 × virtio-net | Alpine 3.21.2 / 6.12.8-0-virt | iproute2 6.11.0, Python 3.12.8, iperf3 3.17.1 |
| host2 (Alpine-Host-2) | traffic receiver | 2 | 2048 MB | 2 × virtio-net | same as host1 | same as host1 |

Router NIC offloads: TSO, GSO and GRO are **on** for eth2 on all routers (affects packet sizes seen by `tc`). Default qdisc without policy: `pfifo_fast`.

Other nodes in the project (Golden templates, Alpine-Host-3..6) are not part of experiments and should be **stopped** during runs.

## 5. Topology and addressing

Management network 192.168.200.0/24 (BridgeSW, Dynamips Ethernet switch):

| Device | eth0 |
|---|---|
| Host PC (tap-gns3) | 192.168.200.1, 192.168.200.2 (controller / NTP / default gateway for routers) |
| core1 | 192.168.200.11 |
| dist1 | 192.168.200.21 |
| dist2 | 192.168.200.22 |
| host1 | 192.168.200.31 |
| host2 | 192.168.200.32 |

Data plane:

| Link | Subnet | Endpoints |
|---|---|---|
| host1 – dist1 | 10.10.1.0/24 | host1 eth1 .100, dist1 eth1 .1 |
| dist1 – core1 | 10.255.1.0/30 | dist1 eth2 .2, core1 eth1 .1 |
| core1 – dist2 | 10.255.2.0/30 | core1 eth2 .1, dist2 eth2 .2 |
| dist2 – host2 | 10.10.2.0/24 | dist2 eth1 .1, host2 eth1 .100 |

Routing: OSPF (router IDs core1 1.1.1.1, dist1 2.2.2.1, dist2 2.2.2.2). Traffic path: host1 → dist1 → core1 → dist2 → host2. Bottleneck: dist1 eth2, link rate from `qos/policy.json` (`link_mbit`).

Host ↔ lab connection: NetworkManager TAP interface `tap-gns3` (persistent, MTU 1500), attached to GNS3 Cloud node `Cloud2`, port e0 of BridgeSW.

## 6. Time synchronisation

- Host: chrony, stratum 2 from internet servers, typical offset < 1 ms. Serves the lab (`allow 192.168.200.0/24`, `local stratum 10`).
- Lab nodes: chrony clients using `server 192.168.200.2 iburst`.
- Measured offset vs host (2026-12-21): routers < 0.7 ms; host1/host2 **not synced yet** (fix pending). Re-measure with `chronyc -n sources` / `tracking` after fixing.
- One-way delay measurements are only valid from <date of fix> onwards.

## 7. Automation and measurement tools (host)

| Tool | Version |
|---|---|
| Python (system) / uv | 3.13.5 / 0.13.17 |
| iperf3 | 3.18 |
| irtt | 0.9.0 |
| tcpdump / libpcap | 4.99.5 / 1.10.5 |
| tshark | 4.4.19 |
| rsync | 3.5.0 |
| jq | 1.7 |
| git | 2.47.3 |
| shellcheck | 0.10.0 |

Repository: `qos-lab`, commit recorded per run by `deploy/run_experiment.sh`. SSH access: key `~/.ssh/gns3_lab`, routers as `root`, hosts as `alpine`.

## 8. Known limitations

- All links are emulated and share the host CPU; throughput above `<measured ceiling>` Mbit/s is not realistic. (Measure once with iperf3 host1→host2 without any QoS policy.)
- Guest clocks depend on chrony accuracy (sub-millisecond on routers); one-way delay resolution is bounded by this.
- NIC offloads (TSO/GSO/GRO) are left at defaults.
- Background VMs not used by an experiment are stopped before runs.

## 9. Change log

| Date | Change |
|---|---|
| 2026-12-19 | Testbed migrated from CachyOS (GNS3 3.1 alpha) to Debian 13 (GNS3 3.0.6); project files converted |
| 2026-12-21 | chrony server on host; baseline snapshot taken |
