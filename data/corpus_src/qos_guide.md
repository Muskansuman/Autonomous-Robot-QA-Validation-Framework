---
document_id: nx500-qos
title: Quality of Service Configuration Guide
document_type: configuration_guide
product: nx500
version: "2.0"
published_at: "2026-02-15"
updated_at: "2026-02-15"
target_format: md
---

# Quality of Service Configuration Guide

## QoS Concepts

### Classification and Marking

Quality of Service (QoS) treats traffic classes differently during congestion. Classification identifies traffic using access lists, DSCP values or application signatures. Marking writes a Differentiated Services Code Point (DSCP) value into the IP header so that downstream devices can apply the same treatment without reclassifying. Common markings are EF (46) for voice, AF41 (34) for video and CS6 (48) for network control.

### Queueing and Scheduling

When an interface is congested, packets wait in queues. A strict priority queue is always serviced first and suits voice, but it must be policed so that it cannot starve other queues. Weighted fair queueing shares the remaining bandwidth between classes according to configured percentages.

### Policing Versus Shaping

A policer drops or re-marks traffic that exceeds a rate immediately. A shaper buffers excess traffic and sends it later, smoothing bursts at the cost of added delay. Shape on the customer side of a WAN link to the contracted rate so that the provider's policer does not drop traffic.

## Configuring QoS

### Defining a Policy

```
class-map match-any VOICE
 match dscp ef
policy-map WAN-OUT
 class VOICE
  priority percent 20
 class class-default
  bandwidth remaining percent 100
  random-detect
interface ge-0/0/0
 service-policy output WAN-OUT
```

### Weighted Random Early Detection

WRED drops a small proportion of packets before a queue is full, which causes TCP senders to slow down gradually and avoids global synchronisation of TCP flows. WRED should not be applied to the voice queue.

## Verifying QoS

### Queue Statistics

Use `show qos interface <name> queue` to display packets matched, transmitted and dropped per class. Drops in the priority class mean that the priority bandwidth is too small for the offered voice load. Drops in class-default during busy hours are expected on a congested link.
