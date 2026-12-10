---
document_id: nx500-monitoring
title: Monitoring with SNMP, Syslog and Telemetry
document_type: configuration_guide
product: nx500
version: "2.0"
published_at: "2026-02-22"
updated_at: "2026-03-02"
target_format: html
---

# Monitoring with SNMP, Syslog and Telemetry

## SNMP

### SNMPv3 Configuration

Use SNMPv3 with authentication and privacy (authPriv). SNMPv1 and v2c send community strings in clear text and should be disabled.

```
snmp-server group NMS v3 priv
snmp-server user nms-poller NMS v3 auth sha256 <auth-key> priv aes256 <priv-key>
snmp-server host 192.0.2.50 version 3 priv nms-poller
```

### Polling Interval and CPU Load

Polling large tables such as the routing table or the ARP table every few seconds can raise control-plane CPU utilisation. Poll interface counters every 60 to 300 seconds and avoid walking the full routing table. Use 64-bit high-capacity counters (ifHCInOctets) on links faster than 100 Mbit/s, because 32-bit counters wrap too quickly.

### SNMP Traps

Traps notify the management station of events such as link down and alarm raise. Traps are sent over UDP and can be lost; informs are acknowledged and retransmitted. Configure trap sources so that the station can identify the device consistently.

## Syslog

### Remote Logging

Send logs to at least two remote servers. Set the severity threshold to informational for remote logging and use a consistent source interface. Ensure that timestamps include the time zone and milliseconds, and that the clock is synchronised with NTP.

## Streaming Telemetry

### gNMI Subscriptions

Streaming telemetry pushes data from the router instead of polling it. The NX-500 supports gNMI subscriptions over TLS on port 57400. Sample interface counters every 10 seconds to detect microbursts and short-lived loss that five-minute SNMP averages hide.

### Choosing Between SNMP and Telemetry

SNMP is universally supported and suits inventory and slow-changing state. Telemetry provides higher resolution with lower CPU cost per data point and suits capacity planning and fault detection. Many networks use both.
