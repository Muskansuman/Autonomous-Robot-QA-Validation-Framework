---
document_id: nx500-bgp
title: BGP Configuration Guide for NX-500
document_type: configuration_guide
product: nx500
version: "2.0"
published_at: "2026-02-10"
updated_at: "2026-02-25"
target_format: html
---

# BGP Configuration Guide for NX-500

## BGP Concepts

### Path Vector Routing

Border Gateway Protocol (BGP) is the path-vector protocol used between autonomous systems. Peers exchange prefixes along with attributes such as AS path, next hop, local preference, MED and communities. External BGP (eBGP) runs between different autonomous systems and internal BGP (iBGP) runs within one.

### Best Path Selection

When several paths exist for a prefix, the router prefers, in order: the highest weight, the highest local preference, locally originated routes, the shortest AS path, the lowest origin type, the lowest MED, eBGP over iBGP, the lowest IGP metric to the next hop, and finally the lowest router ID. Local preference is the usual tool to choose an outbound exit; AS path prepending influences inbound traffic.

## Configuring Peers

### eBGP Neighbor

```
router bgp 65010
 neighbor 203.0.113.1 remote-as 64500
 neighbor 203.0.113.1 description ISP-A
 address-family ipv4 unicast
  neighbor 203.0.113.1 activate
  neighbor 203.0.113.1 prefix-list ISP-A-IN in
  neighbor 203.0.113.1 maximum-prefix 950000 90 restart 15
```

Always apply inbound and outbound filters to eBGP peers. Without an outbound filter a multi-homed site can accidentally become a transit network.

### iBGP and Route Reflectors

iBGP does not change the next hop by default and requires a full mesh of sessions. Use route reflectors to avoid the full mesh in larger networks. Configure `next-hop-self` on border routers so that internal peers can reach the external next hop.

### Hold and Keepalive Timers

The default keepalive is 60 seconds and the hold time is 180 seconds. The negotiated hold time is the lower of the two values offered. Lower timers detect failure faster but risk session resets during CPU spikes; prefer BFD for fast failure detection.

## Troubleshooting BGP

### Session Stuck in Active or Idle

A session in Active is trying to open a TCP connection and failing. Check reachability to the peer address, the update source if peering from a loopback, eBGP multihop when peers are not directly connected, and any access list that blocks TCP port 179. A session in Idle with a reason of maximum prefixes will stay down until the restart interval expires or it is cleared manually.

### Prefixes Not Advertised

If a prefix is not advertised, confirm that it exists in the routing table exactly as specified in the network statement, that the outbound prefix list permits it, and that it is the best path. Use `show bgp neighbor <address> advertised-routes` to see what was actually sent.

### Route Flapping and Dampening

Route flap dampening assigns a penalty each time a prefix withdraws and is re-advertised. When the penalty exceeds the suppress limit the prefix is not used until it decays below the reuse limit. Dampening can delay recovery after a legitimate outage, so it is disabled by default.
