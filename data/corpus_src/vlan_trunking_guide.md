---
document_id: nx300-vlan
title: NX-300 Switch VLAN and Trunking Guide
document_type: configuration_guide
product: nx300
version: "3.1"
published_at: "2026-01-20"
updated_at: "2026-01-28"
target_format: html
---

# NX-300 Switch VLAN and Trunking Guide

## VLAN Fundamentals

### What a VLAN Is

A virtual LAN (VLAN) is a separate layer 2 broadcast domain on a shared switch. Hosts in different VLANs cannot communicate without a router or a layer 3 switch interface. VLAN IDs 1 to 4094 are valid; VLAN 1 is the default and should not carry user traffic.

### Access and Trunk Ports

An access port carries traffic for one untagged VLAN. A trunk port carries several VLANs and adds an IEEE 802.1Q tag to identify each frame's VLAN. The native VLAN on a trunk is sent untagged; both ends of the trunk must agree on the native VLAN.

## Configuring VLANs

### Creating VLANs and Access Ports

```
vlan 20
 name VOICE
interface ge1/0/5
 switchport mode access
 switchport access vlan 20
```

### Configuring a Trunk

```
interface xe1/0/49
 switchport mode trunk
 switchport trunk allowed vlan 10,20,30
 switchport trunk native vlan 999
```

Restrict the allowed VLAN list to the VLANs that are needed. Use an unused VLAN as the native VLAN to prevent VLAN hopping attacks.

## Troubleshooting VLANs

### Native VLAN Mismatch

If the two ends of a trunk use different native VLANs, untagged frames are placed into the wrong VLAN, which merges two broadcast domains. The switch logs a native VLAN mismatch message from CDP or LLDP. Set the same native VLAN on both ends.

### Host Cannot Reach Its Gateway

Check that the access port is in the correct VLAN with `show vlan brief`, that the VLAN is allowed on every trunk toward the router, and that the router subinterface uses the same VLAN ID with `encapsulation dot1q`. A VLAN that is missing from a trunk allowed list is the most common cause.

### Spanning Tree Blocking

Spanning Tree Protocol (STP) blocks redundant ports to prevent loops. A port in blocking state forwards no data. Check the root bridge with `show spanning-tree vlan <id>`. Set the root bridge priority deliberately on a core switch; an unplanned root can force traffic over a slow path. Enable BPDU guard on access ports so that a rogue switch cannot change the topology.
