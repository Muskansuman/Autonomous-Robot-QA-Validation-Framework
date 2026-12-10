---
document_id: nx500-ha
title: High Availability and VRRP Guide
document_type: configuration_guide
product: nx500
version: "2.0"
published_at: "2026-02-18"
updated_at: "2026-02-18"
target_format: md
---

# High Availability and VRRP Guide

## First-Hop Redundancy

### How VRRP Works

Virtual Router Redundancy Protocol (VRRP) lets two or more routers share a virtual IP address that hosts use as their default gateway. The router with the highest priority becomes master and answers ARP for the virtual address; the others are backups. The master sends advertisements every second; if backups stop receiving them for three intervals, the highest-priority backup takes over.

### Configuring VRRP

```
interface ge-0/0/2
 ip address 10.10.0.2 255.255.255.0
 vrrp 10 ip 10.10.0.1
 vrrp 10 priority 120
 vrrp 10 preempt delay 60
 vrrp 10 track ge-0/0/0 decrement 30
```

Preemption lets a higher-priority router reclaim the master role after it recovers. A preempt delay gives routing protocols time to converge before the router takes traffic.

### Interface Tracking

Tracking lowers the VRRP priority when an uplink fails, so that the backup router with a working uplink becomes master. Without tracking, a router whose WAN link is down would remain master and black-hole traffic.

## Troubleshooting VRRP

### Both Routers Are Master

If both routers report master, they are not receiving each other's advertisements. Check that the LAN between them is working, that the VRRP group number and authentication match, and that multicast 224.0.0.18 is not blocked. This split-brain condition causes duplicate ARP replies and intermittent connectivity for hosts.

### Frequent Master Changes

Repeated master changes indicate lost advertisements, a flapping tracked interface, or CPU starvation on the master. Review the VRRP state change alarm history and the interface error counters on the LAN.

## Supervisor Redundancy

### Stateful Switchover

On chassis models with two supervisors, stateful switchover keeps forwarding while the standby supervisor takes control. Configuration and protocol state are synchronised continuously. Use `show ha status` to confirm that the standby is in the hot-standby state before maintenance.
