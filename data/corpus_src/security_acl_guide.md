---
document_id: nx500-security
title: Security Hardening and Access Control Lists
document_type: configuration_guide
product: nx500
version: "2.0"
published_at: "2026-02-28"
updated_at: "2026-03-04"
target_format: md
---

# Security Hardening and Access Control Lists

## Access Control Lists

### ACL Processing Order

Access control lists (ACLs) are evaluated from top to bottom and stop at the first match. Every ACL ends with an implicit deny of all traffic, so an ACL that contains only deny entries blocks everything. Place specific entries before general ones and add a final explicit deny with the log keyword if denied traffic must be visible.

### Applying an ACL

```
ip access-list extended EDGE-IN
 permit tcp any host 192.0.2.10 eq 443
 deny ip 10.0.0.0 0.255.255.255 any
 permit ip any any
interface ge-0/0/0
 ip access-group EDGE-IN in
```

Apply inbound filters as close to the source as possible. Changing an applied ACL takes effect immediately, so edit a copy and swap it in to avoid a temporary lockout.

## Management Plane Protection

### Restricting SSH Access

Allow SSH only from management prefixes with `line vty 0 15` and `access-class MGMT in`. Disable Telnet and HTTP. Use key-based authentication for automation accounts and enable login blocking after repeated failures with `login block-for 120 attempts 5 within 60`.

### AAA with TACACS+

Centralise authentication, authorisation and accounting with TACACS+. Configure a local fallback account for use only when all TACACS+ servers are unreachable. Command accounting records every command with the username, which supports change audits.

## Control Plane Policing

### Protecting the CPU

Control plane policing (CoPP) rate-limits traffic destined to the router itself, such as routing protocol packets, ICMP and management sessions. Without CoPP, a flood of traffic to the router address can push CPU utilisation to 100 percent and cause routing adjacencies to drop. Keep routing protocol classes generous and ICMP classes strict.

## Unicast Reverse Path Forwarding

### Anti-Spoofing with uRPF

Strict uRPF drops packets whose source address is not reachable through the interface on which they arrived. Use strict mode on single-homed customer interfaces and loose mode on multi-homed links, where asymmetric routing would otherwise drop legitimate traffic.
