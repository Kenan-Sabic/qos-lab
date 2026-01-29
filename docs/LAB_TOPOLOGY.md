# Lab Topology

## Management network: 192.168.200.0/24

### Devices:
- core1 (router): 192.168.200.11 (eth0)
- dist1 (router): 192.168.200.21 (eth0)
- dist2 (router): 192.168.200.22 (eth0)
- host1 (sender): 192.168.200.31 (eth0)
- host2 (receiver): 192.168.200.32 (eth0)
- controller: 192.168.200.2 (gns3-bridge interface)

## Distribution network 1: 10.10.1.0/24

### Devices:
- host1 (sender) : 10.10.1.100 (eth1)
- dist1 (router): 10.10.1.1 (eth1)

## Core network 1: 10.255.1.0/30

### Devices
- dist1 (router): 10.255.1.2 (eth2)
- core1 (router): 10.255.1.1 (eth1)

## Core network 2: 10.255.2.0/30

### Devices:
- core1: 10.255.2.1 (eth2)
- dist2: 10.255.2.2 (eth2)

## Distribution network2: 10.10.2.0/24

### Devices:
- dist2: 10.10.2.1 (eth1)
- host2: 10.10.2.100 (eth1)

## Bottleneck interface: eth2 on dist routers

Traffic path:
host1 -> dist1 -> core1 -> dist2 -> host2
