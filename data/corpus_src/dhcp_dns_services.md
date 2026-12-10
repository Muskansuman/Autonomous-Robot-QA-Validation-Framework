---
document_id: nx500-dhcp-dns
title: DHCP and DNS Services Guide
document_type: configuration_guide
product: nx500
version: "2.0"
published_at: "2026-02-12"
updated_at: "2026-02-12"
target_format: md
---

# DHCP and DNS Services Guide

## DHCP Server

### Configuring a DHCP Pool

```
ip dhcp excluded-address 10.20.0.1 10.20.0.20
ip dhcp pool USERS
 network 10.20.0.0 255.255.255.0
 default-router 10.20.0.1
 dns-server 10.20.0.1
 lease 1
```

Exclude addresses used by gateways, printers and servers before creating the pool, otherwise the router may lease an address that is already in use.

### DHCP Relay

When the DHCP server is on another subnet, configure a relay agent on the client-facing interface with `ip helper-address <server>`. The relay converts the client broadcast into a unicast to the server and inserts the gateway address so that the server selects the right pool.

## Troubleshooting DHCP

### Clients Receive APIPA Addresses

A client that assigns itself a 169.254.x.x address did not receive any DHCP offer. Check that the pool has free addresses with `show ip dhcp pool`, that the helper address is configured on the correct VLAN interface, and that no ACL blocks UDP ports 67 and 68. Address conflicts are listed with `show ip dhcp conflict`.

### Pool Exhaustion

If the pool is exhausted, leases are not being released fast enough for the number of clients. Shorten the lease time for guest networks, enlarge the subnet, or clear stale bindings. A rogue device requesting many addresses with random MAC addresses can also exhaust a pool; DHCP snooping on the access switches limits this.

## DNS Proxy

### Name Resolution Failures

The router can act as a DNS proxy that forwards queries to upstream resolvers. If clients can reach IP addresses but not names, check `show ip dns servers`, confirm that UDP and TCP port 53 are permitted to the upstream resolvers, and test with `nslookup` from the router. Responses larger than 512 bytes need TCP or EDNS; a firewall that blocks TCP 53 breaks some lookups.
