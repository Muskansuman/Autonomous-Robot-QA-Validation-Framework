---
document_id: nx500-syslog
title: NX-500 System Log Message Reference
document_type: error_reference
product: nx500
version: "2.0"
published_at: "2026-03-01"
updated_at: "2026-03-12"
target_format: md
---

# NX-500 System Log Message Reference

## Message Format

Each syslog message has the form `%FACILITY-SEVERITY-MNEMONIC: text`. Severity 0 is emergency and severity 7 is debug. Configure remote logging with `logging host <address> transport udp port 514`. Messages below are grouped by facility.

## Interface Messages

### %LINK-3-UPDOWN

Text: `Interface <name>, changed state to down`. The physical link on the interface changed state. If the message repeats frequently the interface is flapping; see the interface flapping alarm. Check the cable, the optic and the remote device.

### %ETH-4-DUPLEX_MISMATCH

Text: `Duplex mismatch discovered on <name>, local full, remote half`. The router detected through LLDP that the neighbour uses a different duplex mode. Configure both sides identically. Expect late collisions and CRC errors until the mismatch is fixed.

### %ETH-3-RX_FCS_ERR

Text: `Excessive FCS errors on <name>`. Frames are arriving with a bad frame check sequence. This is the same condition reported as CRC errors in the interface counters and indicates physical-layer corruption.

### %OPTIC-4-RX_POWER_LOW

Text: `Rx power -18.2 dBm below threshold -14.0 dBm on <name>`. Received light is below the transceiver warning threshold. Clean the fibre connectors and check the link budget.

## Routing Protocol Messages

### %OSPF-5-ADJCHG

Text: `Nbr <router-id> on <name> from FULL to DOWN, Neighbor Down: Dead timer expired`. The OSPF neighbour stopped sending hellos for longer than the dead interval. Check the link, the CPU load on the neighbour, and any access list that could block multicast 224.0.0.5.

### %OSPF-4-MTU_MISMATCH

Text: `Nbr <router-id> stuck in EXSTART, interface MTU 1500 differs from neighbour MTU 9000`. OSPF adjacency cannot leave the EXSTART or EXCHANGE state because database description packets are dropped. Set the same IP MTU on both ends of the link.

### %OSPF-4-AUTH_FAIL

Text: `Authentication failure from <address> on <name>`. The received OSPF packet has a wrong key or key ID. Compare the authentication type, key ID and key string on both neighbours.

### %BGP-3-NOTIFICATION

Text: `sent to neighbor <address> 4/0 (hold time expired)`. The local router did not receive a keepalive or update within the hold time. Check reachability to the peer, packet loss on the path, and CPU load. Code 6/2 means administrative shutdown by the peer and code 6/1 means the maximum prefix limit was reached.

### %BGP-5-ADJCHANGE

Text: `neighbor <address> Up` or `Down`. The BGP session changed state. Correlate a Down event with a NOTIFICATION message to find the reason.

## System Messages

### %SYS-2-MALLOCFAIL

Text: `Memory allocation of <bytes> bytes failed, pool Processor`. A process could not allocate memory. The system may become unstable. Check `show memory summary`, identify the largest consumer, and schedule a reload in a maintenance window if memory is fragmented.

### %SYS-5-CONFIG_I

Text: `Configured from console by <user> on vty0`. The configuration was changed. Use this message with the AAA accounting log to audit who changed what.

### %SYS-3-CPUHOG

Text: `Task <name> ran for 2500 ms`. A process held the CPU for too long without yielding. Occasional messages during large routing updates are normal; repeated messages for the same task should be reported to support with a support bundle.

### %NTP-4-UNSYNC

Text: `NTP sync is lost`. The clock is no longer disciplined by an NTP server. See the NTP synchronisation alarm for recovery.

## Security Messages

### %SEC-6-ACL_DENY

Text: `list EDGE-IN denied tcp 198.51.100.7(51544) -> 192.0.2.10(22), 1 packet`. A packet matched a deny entry that has the log keyword. High rates of these messages can increase CPU load; use rate limiting with `logging rate-limit`.

### %SSH-4-AUTH_FAILED

Text: `SSH authentication failed for user <user> from <address>`. A login attempt failed. Repeated failures from one source indicate a brute-force attempt; restrict management access to trusted prefixes and enable login blocking.

### %IPSEC-3-REPLAY

Text: `Replay check failed, connection id <id>, sequence number <n>`. An IPsec packet arrived outside the anti-replay window. Causes include QoS reordering on the path or a very high packet rate. Increase the replay window size or ensure that QoS does not reorder packets in the same security association.
