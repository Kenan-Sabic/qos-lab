
from dataclasses import dataclass

@dataclass(frozen=True)
class TrafficProfile:
    name: str
    dscp: int          # 0-63
    dport: int         # UDP destination port
    payload_size: int  # payload bytes (excluding IP/UDP headers)

# Standard DSCP mapping
PROFILES = {
    "voip":  TrafficProfile(name="voip",  dscp=46, dport=5001, payload_size=160),
    "video": TrafficProfile(name="video", dscp=34, dport=5002, payload_size=1200),
    "bulk":  TrafficProfile(name="bulk",  dscp=8,  dport=5003, payload_size=1400),
    "be":    TrafficProfile(name="be",    dscp=0,  dport=5004, payload_size=1000),
}

def dscp_to_tos(dscp: int) -> int:
    """IPv4 TOS: DSCP (6 bits) << 2, ECN=0."""
    if not (0 <= dscp <= 63):
        raise ValueError("DSCP must be 0..63")
    return dscp << 2

