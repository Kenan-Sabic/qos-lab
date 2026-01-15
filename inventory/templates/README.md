Purpose

This directory contains example configuration templates used to bootstrap devices in the QoS lab.
These files are not deployed automatically – they exist as reference material in case a device needs to be rebuilt from a golden image.

Actual device configs are not tracked in git to avoid noise and machine-specific details.

Lab Topology Overview
Device	Role	Management IP	User
dist1	Router	192.168.200.21	root
dist2	Router	192.168.200.22	root
host1	Sender	192.168.200.31	alpine
host2	Receiver	192.168.200.32	alpine
Management Network
192.168.200.0/24
Gateway: your PC / management router

Traffic Network (example)
host1 ---- dist1 ---- dist2 ---- host2
10.10.1.0/24          10.10.2.0/24

Example Directory Layout
inventory/templates/
├── host.interfaces.example
├── router.frr.conf.example
└── README.md

Host Example

File: host.interfaces.example

Used for Alpine hosts (host1, host2)

Example:

auto lo
iface lo inet loopback

auto eth0
iface eth0 inet static
    address 192.168.200.31
    netmask 255.255.255.0
    gateway 192.168.200.1

auto eth1
iface eth1 inet static
    address 10.10.1.100
    netmask 255.255.255.0


Adjust:

address for each host

gateway if needed

Applied at:

/etc/network/interfaces


Restart networking:

rc-service networking restart

Router Example

File: router.frr.conf.example

Example:

frr version 8.x
frr defaults traditional
hostname dist1
log syslog informational
service integrated-vtysh-config

interface eth0
 ip address 192.168.200.21/24

interface eth1
 ip address 10.10.1.1/24

interface eth2
 ip address 10.10.2.1/24

ip forwarding

!
line vty
!


Applied at:

/etc/frr/frr.conf


Reload:

systemctl restart frr

Software Installed
Routers (Alpine / Debian style)

Required:

apk add iproute2 python3
apk add frr


Optional:

apk add tcpdump iperf3

Hosts (Alpine)
apk add python3 iproute2 tcpdump iperf3
apk add doas


Enable doas:

/etc/doas.conf
permit nopass alpine

Python Environment

Traffic tools run on:

Python ≥ 3.10

No virtualenv required on hosts

Bytecode disabled:

export PYTHONDONTWRITEBYTECODE=1

Deployment Paths

Used by automation:

Device	Path
Routers	/root/testbed/qos
Hosts	/home/alpine/testbed/traffic

Controlled by:

inventory/devices.json

Golden Image Notes

When rebuilding a VM:

Set hostname

Configure interfaces

Install packages

Enable SSH

Add your SSH key

Disable DHCP (optional)

Verify:

ip a
ping 192.168.200.1

Why configs are not tracked

Device configs are environment-specific

This repo focuses on automation + experimentation

Templates preserve reproducibility without clutter

Related Files

Inventory: inventory/devices.json

Deployment: deploy/push_all.sh

Runner: deploy/run_experiment.sh

QoS scripts: qos/

Recommended Usage

Copy template:

cp host.interfaces.example /etc/network/interfaces


Edit addresses

Restart networking

Add device to inventory

Status

These templates reflect the lab as of:

January 2026

Rebuild Checklist (Golden Image → Working Lab Node)

Use this whenever you recreate a host or router VM.

1. Base OS

Install Alpine Linux (or your chosen distro)

Set hostname

hostnamectl set-hostname host1   # or dist1, etc


Set correct timezone

setup-timezone

2. Networking
Disable DHCP (if static setup)
rc-service dhcpcd stop
rc-update del dhcpcd

Configure interfaces
vi /etc/network/interfaces


Use template from:

inventory/templates/host.interfaces.example
inventory/templates/router.interfaces.example


Restart networking:

rc-service networking restart


Verify:

ip a
ip route
ping 192.168.200.1

3. DNS

Edit:

vi /etc/resolv.conf


Example:

nameserver 1.1.1.1
nameserver 8.8.8.8


(Optional) prevent overwrite:

chattr +i /etc/resolv.conf

4. Package Installation
Hosts
apk add python3 iproute2 tcpdump iperf3 doas rsync

Routers
apk add python3 iproute2 tcpdump iperf3 rsync
apk add frr


Verify:

python3 --version
tc -V

5. Enable Routing (routers only)
echo "net.ipv4.ip_forward=1" >> /etc/sysctl.conf
sysctl -p

6. FRR Setup (routers)
vi /etc/frr/frr.conf


Use template:

inventory/templates/router.frr.conf.example


Enable:

rc-service frr start
rc-update add frr


Verify:

vtysh
show ip route

7. SSH Access

Enable:

rc-service sshd start
rc-update add sshd

Add your key
mkdir -p ~/.ssh
vi ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys


Test:

ssh user@device-ip

8. Sudo / Doas (hosts)

Edit:

vi /etc/doas.conf


Add:

permit nopass alpine


Test:

doas id

9. Directory Layout

Create:

mkdir -p ~/testbed


Expected:

Device	Path
Routers	/root/testbed/qos
Hosts	/home/alpine/testbed/traffic
10. Deploy Code

From your PC:

bash deploy/push_all.sh


Verify on device:

ls ~/testbed

11. Validation
Hosts
python3 run.py --help
python3 receiver.py --help

Routers
python3 apply.py qos/policy.json
tc qdisc show dev eth2

12. Inventory Update

Edit:

inventory/devices.json


Verify:

bash deploy/push_all.sh

13. Snapshot (Optional)

Once clean:

Take VM snapshot

Label: golden-host / golden-router

Quick Health Check
Check	Command
IP	ip a
Routes	ip route
Internet	ping 1.1.1.1
SSH	ssh user@ip
Python	python3 -V
tc	tc qdisc show
When To Rebuild

VM corrupted

Packages broken

Kernel upgrade issues

GNS3 problems


