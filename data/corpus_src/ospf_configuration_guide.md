---
document_id: nx500-ospf
title: OSPF Configuration Guide for NX-500
document_type: configuration_guide
product: nx500
version: "2.0"
published_at: "2026-02-10"
updated_at: "2026-02-20"
target_format: md
---

# OSPF Configuration Guide for NX-500

## OSPF Concepts

### Link-State Routing

Open Shortest Path First (OSPF) is a link-state interior gateway protocol. Each router floods link-state advertisements (LSAs) describing its links, builds an identical link-state database, and runs the Dijkstra shortest path first algorithm to compute routes. Cost is derived from interface bandwidth by default.

### Areas and the Backbone

OSPF networks are divided into areas to limit LSA flooding and SPF computation. Area 0 is the backbone and every other area must connect to it, either directly or through a virtual link. Area border routers (ABRs) summarise routes between areas. Stub areas block external LSAs to reduce the database size on small routers.

### Neighbor States

An adjacency moves through Down, Init, 2-Way, ExStart, Exchange, Loading and Full. Routers on a broadcast segment elect a designated router (DR) and a backup designated router (BDR); other routers stay in 2-Way with each other, which is normal. An adjacency stuck in ExStart or Exchange usually indicates an MTU mismatch.

## Basic Configuration

### Enabling OSPF

Enable the process and assign interfaces to an area:

```
router ospf 1
 router-id 10.255.0.1
 network 10.0.0.0 0.0.0.255 area 0
 passive-interface default
 no passive-interface ge-0/0/1
```

Always set an explicit router ID so that it does not change when loopback addresses change. Make user-facing interfaces passive so that no hellos are sent toward hosts.

### Timers

The default hello interval is 10 seconds and the dead interval is 40 seconds on broadcast networks. Both values must match between neighbours or the adjacency will not form. Configure them per interface with `ip ospf hello-interval 5` and `ip ospf dead-interval 20`. For sub-second failure detection, use BFD rather than very low OSPF timers.

### Authentication

Configure SHA-256 authentication per interface with a key chain. Both neighbours must use the same key ID and key string. Mismatched authentication produces authentication failure log messages and the neighbour never reaches the Init state.

## Troubleshooting OSPF

### Neighbor Not Forming

If no neighbour appears in `show ip ospf neighbor`, check that the interface is not passive, that both sides are in the same subnet and area, that hello and dead timers match, that the area type (stub or normal) matches, and that authentication matches. Use `debug ip ospf adj` briefly to see the reason for rejection.

### Missing OSPF Routes

If the adjacency is Full but routes are missing, check the link-state database with `show ip ospf database`. Routes may be filtered by a distribute list, summarised by an ABR, or blocked because the area is a stub. A route that appears in the database but not in the routing table may be losing to a route with a lower administrative distance.
