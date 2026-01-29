# Device Setup

Routers:
- Alpine Linux with frr for routing and tc QoS (iproute2)
- python3
- chrony client

Hosts:
- Alpine Linux
- python3
- doas enabled
- chrony client

Time sync:
- PC runs NTP server
- all lab nodes sync to PC

Automation:
- PC runs automation scripts and testing scenarios
- PC will run network controller (policy engine)
