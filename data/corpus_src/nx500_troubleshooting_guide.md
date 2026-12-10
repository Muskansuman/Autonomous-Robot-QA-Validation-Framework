---
document_id: nx500-tsg-v1.2
title: NX-500 Edge Router Troubleshooting Guide
document_type: technical_guide
product: nx500
version: "1.2"
published_at: "2026-01-15"
updated_at: "2026-02-01"
target_format: pdf
---

# NX-500 Edge Router Troubleshooting Guide

## Overview

This guide describes a structured approach to diagnosing connectivity and performance faults on the NX-500 edge router. Work from the physical layer upward: confirm the link is up, confirm counters are clean, confirm addressing and routing, and only then investigate application behaviour. Record every command output before and after a change so that the fault history can be reviewed later.

## Troubleshooting Methodology

### Define the Symptom

Start by writing down exactly what is failing, for which users, since when, and how often. Distinguish a total outage from degraded service. Intermittent faults need a time window and a reproduction method, otherwise a change cannot be validated. Ask whether the fault follows a user, a device, a port, a VLAN or a site.

### Isolate the Layer

Use a bottom-up model. Layer 1 faults show as link flaps, optical power warnings or CRC errors. Layer 2 faults show as MAC address instability, spanning-tree topology changes or VLAN mismatches. Layer 3 faults show as missing routes, ARP failures or asymmetric paths. Check the lower layer before changing anything above it.

## Connectivity

### Link Down

If an interface reports link down, check the cable, the transceiver and the remote port. Run `show interface brief` to see the administrative and operational state. An interface that is administratively down was disabled by configuration and must be enabled with `no shutdown`. An interface that is administratively up but operationally down usually indicates a physical problem, a speed mismatch, or a remote port that is disabled.

### No Route to Destination

When hosts cannot reach a remote network but the link is up, display the routing table with `show ip route <prefix>`. If the prefix is missing, check that the routing protocol adjacency is established and that the route is not filtered by a prefix list. A default route that points to an unreachable next hop will silently black-hole traffic; confirm the next hop resolves in the ARP table.

### ARP Resolution Failures

Incomplete ARP entries mean the router sent an ARP request but received no reply. Common causes are a wrong subnet mask on the host, a VLAN mismatch between the router subinterface and the switch port, or a firewall on the host that blocks ARP replies. Use `show arp interface <name>` and clear a single stale entry with `clear arp <address>` rather than flushing the whole table.

## Packet Loss

### Intermittent Packet Loss

Intermittent packet loss is most often caused by interface errors, congestion, or a duplex mismatch. Start with `show interface counters errors` and look for incrementing input errors, CRC errors, or output drops. Run an extended ping with a large count, for example `ping 10.0.0.1 count 1000 size 1400`, and compare the loss percentage at different times of day. Loss that rises with traffic load points to congestion or queue drops; loss that is constant regardless of load points to a physical-layer fault.

### Output Drops and Congestion

Output drops occur when the egress queue is full. They indicate that more traffic is being sent to an interface than it can transmit. Check the queue statistics with `show qos interface <name> queue`. Remedies include increasing bandwidth, applying a QoS policy that protects critical traffic, or shaping traffic upstream. Output drops on a single queue usually mean that the queue limit for that class is too small.

### CRC Errors

Cyclic redundancy check (CRC) errors mean that received frames were corrupted in transit. They are almost always a physical-layer problem: a damaged cable, a dirty fibre connector, a failing transceiver, or electrical interference. CRC errors that increase steadily on a copper port that also shows late collisions strongly suggest a duplex mismatch. Clean or replace the fibre patch lead before replacing the optic.

### Duplex Mismatch

A duplex mismatch occurs when one side of a link runs full duplex and the other runs half duplex, typically because one side is hard-coded and the other auto-negotiates. The half-duplex side reports late collisions and the full-duplex side reports CRC and runt errors. Throughput is acceptable at low load and collapses at high load. Configure both sides to auto-negotiate, or hard-code both sides to the same speed and duplex.

## Latency and Jitter

### High Latency

Measure latency with `ping` and `traceroute` from the router itself to separate the WAN from the LAN. A sudden increase at one hop of a traceroute indicates where delay is introduced, but routers often deprioritise ICMP sent to their control plane, so a single high hop that does not carry forward to later hops is not a fault. Sustained high latency with no loss usually indicates queueing delay caused by bufferbloat on a congested link.

### Jitter for Voice Traffic

Jitter is variation in packet delay. Voice and video are sensitive to jitter above about 30 ms. Ensure that voice traffic is marked with DSCP EF and placed in a priority queue. Check that the marking is preserved end to end; a downstream device that re-marks traffic to best effort will remove the protection.

## MTU Problems

### Path MTU and Fragmentation

Symptoms of an MTU problem are that small packets succeed but large transfers stall, web pages partially load, or VPN sessions connect but carry no data. Test with `ping <address> size 1472 df-bit` and reduce the size until the ping succeeds. Tunnels such as GRE and IPsec add overhead, so the tunnel interface MTU must be lower than the physical MTU. Configure TCP MSS clamping with `ip tcp adjust-mss 1360` on tunnel interfaces.

## Collecting Diagnostics

### Support Bundle

Before opening a support case, collect a support bundle with `request support bundle`. The bundle contains configuration, logs, interface counters and process state. It does not contain private keys. Attach the bundle and a description of the symptom, the time window, and any changes made.
