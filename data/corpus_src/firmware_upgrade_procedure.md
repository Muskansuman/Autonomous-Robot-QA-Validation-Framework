---
document_id: nx500-upgrade
title: NX-500 Firmware Upgrade Procedure
document_type: procedure
product: nx500
version: "2.0"
published_at: "2026-03-05"
updated_at: "2026-03-05"
target_format: pdf
---

# NX-500 Firmware Upgrade Procedure

## Before You Begin

### Prerequisites

Read the release notes for the target version and confirm that the upgrade path is supported; some versions require an intermediate release. Verify that the boot partition has at least 1.5 GB free with `show storage`. Save the running configuration and copy it off the device. Schedule a maintenance window, because a standalone router reloads during the upgrade.

### Verifying the Image

Download the image and its SHA-512 checksum from the support portal. After copying the image to the router, verify it with `request system image verify <file>`. The router refuses to install an image whose signature does not validate. Never install an image that fails verification.

## Upgrade Steps

### Standalone Router

1. Copy the image to the router: `copy scp://user@server/nx500-2.1.0.img flash:`.
2. Verify the image signature and checksum.
3. Install the image: `request system image install flash:nx500-2.1.0.img`.
4. Set the image for the next boot and reload: `request system reboot`.
5. After the reload, confirm the version with `show version` and check alarms, interfaces and routing adjacencies.

### High Availability Pair

Upgrade the standby supervisor first. Run `request ha upgrade standby <file>`, wait for the standby to return to the ready state, then trigger a switchover with `request ha switchover`. Upgrade the former active supervisor last. In-service software upgrade (ISSU) is supported only between minor versions of the same release train.

## Rollback

### Reverting to the Previous Image

The previous image remains in the alternate boot partition. To roll back, run `request system rollback` and reload. Configuration changes made after the upgrade that use features absent from the old version are rejected at boot and logged. Keep the saved pre-upgrade configuration to restore if needed.

### Upgrade Failure Recovery

If the router does not boot after an upgrade, connect to the console and interrupt the boot loader with Ctrl-B. Select the alternate partition from the boot menu. If both partitions are damaged, use USB recovery: copy a recovery image onto a FAT32 USB drive and boot with `boot usb0:recovery.img`.
