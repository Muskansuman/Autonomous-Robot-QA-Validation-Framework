---
document_id: nx500-alarms
title: NX-500 Alarm Reference
document_type: alarm_reference
product: nx500
version: "2.0"
published_at: "2026-03-01"
updated_at: "2026-03-10"
target_format: html
---

# NX-500 Alarm Reference

## Using This Reference

Each alarm has a code in the form NX-ALM-NNNN, a severity, a description, the probable cause and the recommended action. Severities are critical, major, minor and warning. Display active alarms with `show alarms active` and the alarm history with `show alarms history`. An alarm clears automatically when the triggering condition is no longer present.

## Hardware Alarms

### NX-ALM-1001 Power Supply Failure

Severity: critical. One power supply unit has stopped delivering output. Probable cause: the PSU has failed, the power cord is disconnected, or the input circuit breaker has tripped. Action: check the input power and the PSU status LED, then replace the PSU. The router continues to run on the remaining supply but has no redundancy.

### NX-ALM-1002 Fan Tray Failure

Severity: major. One or more fans in the fan tray are not spinning at the expected speed. Probable cause: a failed fan or an obstruction. Action: inspect for blockage and replace the fan tray, which is hot-swappable. Do not leave the router without a fan tray for more than two minutes.

### NX-ALM-1003 Chassis Over-Temperature

Severity: critical. The inlet temperature sensor has exceeded the high threshold of 55 degrees Celsius. Probable cause: a high ambient temperature, a blocked air intake, or a fan failure. Action: verify the room cooling and the front-to-back airflow. If the temperature reaches the shutdown threshold the router powers off line cards to protect the hardware.

### NX-ALM-1004 Line Card Removed

Severity: major. A line card was removed or stopped responding to the supervisor. Probable cause: physical removal, a seating problem, or a line card fault. Action: reseat the card; if the alarm persists check `show platform` for a hardware fault code.

## Interface Alarms

### NX-ALM-2041 Interface Link Down

Severity: major. An interface that is administratively enabled has lost its physical link. Probable cause: a disconnected cable, a failed transceiver, or a remote port that is disabled. Action: check the cable and the optic, then confirm the remote port state. This alarm is not raised for interfaces that are administratively shut down.

### NX-ALM-2042 Interface Flapping

Severity: minor. An interface changed state more than five times in sixty seconds. Probable cause: a marginal optic, a loose connector, or an autonegotiation failure. Action: check the optical receive power and the error counters. Flap dampening suppresses the interface after repeated flaps to protect the routing protocols.

### NX-ALM-2043 High CRC Error Rate

Severity: minor. The CRC error rate on an interface exceeded 1 error per 10,000 frames over five minutes. Probable cause: a damaged cable, a dirty fibre connector, or a duplex mismatch. Action: clean the fibre, replace the patch lead, and confirm both sides use the same duplex setting.

### NX-ALM-2044 Optical Receive Power Low

Severity: minor. The received optical power on a transceiver is below the low warning threshold. Probable cause: a dirty or damaged fibre, excessive fibre length, a bad splice, or a failing remote laser. Action: clean the connectors at both ends and measure the link loss with a light meter. Compare the reading with the transceiver specification.

### NX-ALM-2045 Transceiver Unsupported

Severity: warning. An inserted transceiver is not on the qualified list. Probable cause: a third-party optic. Action: replace it with a qualified optic. Unsupported optics may work but are not covered by technical support and may report incorrect diagnostics.

## Routing Alarms

### NX-ALM-3010 OSPF Neighbor Down

Severity: major. An OSPF adjacency left the FULL state. Probable cause: hello packets are no longer received, the interface went down, an MTU mismatch, or an authentication key mismatch. Action: check the interface, then compare hello and dead intervals, area ID, MTU and authentication on both neighbours.

### NX-ALM-3011 BGP Session Down

Severity: major. A BGP session left the Established state. Probable cause: the TCP session was reset, the hold timer expired, the peer sent a NOTIFICATION, or the maximum-prefix limit was exceeded. Action: run `show bgp neighbor <address>` and read the last reset reason.

### NX-ALM-3012 BGP Maximum Prefix Exceeded

Severity: major. A peer advertised more prefixes than the configured maximum-prefix limit and the session was torn down. Probable cause: a route leak by the peer or a limit set too low. Action: contact the peer and confirm the expected prefix count before raising the limit. Use the restart interval option so the session recovers automatically.

### NX-ALM-3020 Routing Table Near Capacity

Severity: warning. The forwarding table is above 90 percent of its hardware capacity. Probable cause: a full Internet table on a platform profile that does not reserve enough entries. Action: filter unnecessary prefixes, use a default route, or change the forwarding profile.

## System Alarms

### NX-ALM-4001 CPU Utilization High

Severity: minor. Control-plane CPU utilisation has been above 85 percent for five minutes. Probable cause: a routing protocol churn event, a broadcast storm punted to the CPU, or excessive management polling. Action: identify the busy process with `show processes cpu sorted` and review control-plane policing.

### NX-ALM-4002 Memory Utilization High

Severity: major. Free memory is below 10 percent. Probable cause: a large routing table, a memory leak, or a very large number of sessions. Action: check `show memory summary` and the top consumers. Plan a maintenance window if a process is leaking memory.

### NX-ALM-4003 Configuration Commit Failed

Severity: warning. A configuration commit was rejected and rolled back. Probable cause: a validation error, a reference to an object that does not exist, or a lock held by another session. Action: review `show configuration failed` and correct the configuration before committing again.

### NX-ALM-4004 NTP Synchronization Lost

Severity: minor. The system clock is not synchronised to any NTP server. Probable cause: NTP servers are unreachable, an access list blocks UDP port 123, or the authentication key is wrong. Action: run `show ntp associations`. Unsynchronised clocks break certificate validation and make log correlation difficult.

### NX-ALM-4005 Certificate Expiring

Severity: warning. A device certificate expires within 30 days. Action: renew the certificate before expiry. Expired certificates break HTTPS management access, IPsec tunnels that use certificate authentication, and secure syslog.

## High Availability Alarms

### NX-ALM-5001 VRRP State Change

Severity: minor. A VRRP group changed between master and backup. Probable cause: the tracked interface went down, the priority changed, or advertisements from the master were lost. Action: check whether the change was expected. Frequent state changes indicate unstable links between the routers.

### NX-ALM-5002 Configuration Not Synchronized

Severity: major. The standby supervisor configuration differs from the active supervisor. Action: run `request ha sync` and verify with `show ha status`. A failover with unsynchronised configuration may lose recent changes.
