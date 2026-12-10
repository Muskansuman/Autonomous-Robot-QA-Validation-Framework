---
document_id: nx500-vpn
title: Site-to-Site IPsec VPN Guide
document_type: configuration_guide
product: nx500
version: "2.0"
published_at: "2026-02-26"
updated_at: "2026-03-08"
target_format: pdf
---

# Site-to-Site IPsec VPN Guide

## IPsec Concepts

### IKEv2 and Security Associations

IPsec protects traffic between two sites. IKEv2 authenticates the peers, negotiates algorithms and creates security associations (SAs). The IKE SA protects the control channel; child SAs carry user traffic and are rekeyed periodically. Use AES-GCM-256 for encryption and SHA-384 or better for integrity.

### Route-Based VPNs

A route-based VPN uses a virtual tunnel interface (VTI). Traffic is sent into the tunnel by routing rather than by a crypto access list, which allows dynamic routing protocols such as BGP or OSPF to run over the tunnel.

## Configuring a Tunnel

### IKEv2 Proposal and Profile

```
crypto ikev2 proposal PROP1
 encryption aes-gcm-256
 prf sha384
 group 20
crypto ikev2 profile BRANCH
 match identity remote address 198.51.100.20
 authentication local pre-share
 authentication remote pre-share
interface tunnel10
 ip address 172.16.10.1 255.255.255.252
 ip mtu 1400
 ip tcp adjust-mss 1360
 tunnel source ge-0/0/0
 tunnel destination 198.51.100.20
 tunnel protection ipsec profile BRANCH
```

## Troubleshooting VPNs

### Tunnel Does Not Establish

Check that UDP 500 and UDP 4500 are permitted between the peers, that the pre-shared keys match, and that the IKE proposals have at least one algorithm set in common. `show crypto ikev2 sa` shows the negotiation state; a proposal mismatch is logged as NO_PROPOSAL_CHOSEN. When either peer is behind NAT, NAT traversal moves traffic to UDP 4500.

### Tunnel Up but No Traffic

If the SA is up but traffic does not pass, check routing into the tunnel, the encryption and decryption counters in `show crypto ipsec sa`, and the MTU. Counters that increase only in one direction indicate a routing or filtering problem on the far side. Large packets that disappear while pings succeed indicate that the tunnel MTU and TCP MSS are not adjusted for the IPsec overhead.

### Dead Peer Detection

Dead peer detection (DPD) sends liveness checks when no traffic is received. If the peer does not respond, the SAs are deleted so that the tunnel can be re-established or traffic can fail over to a backup path. Configure DPD on both peers with similar intervals.
