"""Rule-based query rewriting.

Produces up to N search variants. The original query is always variant 0 and is
never replaced; rewrites only add terms or split a multi-part question. Rewrites
never touch metadata filters or access constraints (those are passed separately).

Rules:
  * acronym <-> expansion (glossary below)
  * user vocabulary -> documentation vocabulary (e.g. "fiber" -> "fibre", "slow" -> "latency")
  * bare alarm numbers -> alarm codes ("alarm 2041" -> "NX-ALM-2041")
  * multi-part questions are split on " and " / ";" / "?" into sub-queries
"""
from __future__ import annotations

import re

ACRONYMS = {
    "crc": "cyclic redundancy check", "mtu": "maximum transmission unit", "mss": "maximum segment size",
    "vrrp": "virtual router redundancy protocol", "ospf": "open shortest path first",
    "bgp": "border gateway protocol", "qos": "quality of service", "dscp": "differentiated services code point",
    "acl": "access control list", "dom": "digital optical monitoring", "ddm": "digital diagnostics monitoring",
    "dhcp": "dynamic host configuration protocol", "apipa": "169.254 self-assigned address",
    "stp": "spanning tree protocol", "bpdu": "bridge protocol data unit", "copp": "control plane policing",
    "urpf": "unicast reverse path forwarding", "dpd": "dead peer detection", "ntp": "network time protocol",
    "snmp": "simple network management protocol", "psu": "power supply unit", "issu": "in-service software upgrade",
    "lsa": "link-state advertisement", "abr": "area border router", "dr": "designated router",
    "vti": "virtual tunnel interface", "wred": "weighted random early detection", "ef": "expedited forwarding",
    "fcs": "frame check sequence", "ike": "internet key exchange", "aaa": "authentication authorization accounting",
    "gnmi": "streaming telemetry", "vlan": "virtual lan", "arp": "address resolution protocol",
    "rx": "receive", "tx": "transmit", "ha": "high availability", "sfp": "transceiver optic",
}
EXPANSION_TO_ACRONYM = {v: k for k, v in ACRONYMS.items() if " " in v}

VOCAB = {
    r"\bfiber\b": "fibre", r"\butilization\b": "utilisation", r"\bsynchronization\b": "synchronisation",
    r"\bslow(ness)?\b": "high latency delay", r"\blag(gy)?\b": "latency", r"\bdropping packets\b": "packet loss",
    r"\bdrops?\b": "packet loss output drops", r"\blight levels?\b": "optical receive power dbm",
    r"\bfirmware update\b": "firmware upgrade image install", r"\breboot\b": "reload",
    r"\bgateway redundancy\b": "vrrp first-hop redundancy", r"\bwon'?t come up\b": "not forming down",
    r"\bkeeps? going up and down\b": "flapping", r"\bbouncing\b": "flapping link state change",
    r"\bhot\b": "temperature", r"\bovers?heating\b": "over-temperature", r"\bself-assigned\b": "apipa 169.254",
    r"\bbrute[- ]force\b": "authentication failed login block", r"\bvpn\b": "ipsec tunnel",
    r"\brollback\b": "rollback revert previous image", r"\bspoof(ing|ed)?\b": "anti-spoofing urpf",
}

_ALARM_NUM = re.compile(r"\balarm\s+(?:code\s+)?(\d{4})\b", re.I)
_SPLIT = re.compile(r"\s*(?:\?|;|\band (?:how|what|why|which|when)\b)\s*", re.I)


def expand(query: str) -> str:
    q = query.lower()
    extra: list[str] = []
    for tok in re.findall(r"[a-z0-9]+", q):
        if tok in ACRONYMS and ACRONYMS[tok] not in q:
            extra.append(ACRONYMS[tok])
    for phrase, acr in EXPANSION_TO_ACRONYM.items():
        if phrase in q and not re.search(rf"\b{acr}\b", q):
            extra.append(acr)
    for pattern, repl in VOCAB.items():
        if re.search(pattern, q):
            extra.append(repl)
    for m in _ALARM_NUM.finditer(query):
        extra.append(f"NX-ALM-{m.group(1)}")
    return query if not extra else query + " " + " ".join(dict.fromkeys(extra))


def rewrite(query: str, max_variants: int = 3) -> list[str]:
    variants = [query]
    expanded = expand(query)
    if expanded != query:
        variants.append(expanded)
    parts = [p.strip(" ,.") for p in _SPLIT.split(query) if p and len(p.strip().split()) >= 3]
    if len(parts) > 1:
        variants.extend(expand(p) for p in parts)
    out: list[str] = []
    for v in variants:
        if v not in out:
            out.append(v)
    return out[:max_variants]
