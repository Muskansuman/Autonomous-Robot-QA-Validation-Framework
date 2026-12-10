---
document_id: nx500-optics
title: Optical Transceivers and Digital Optical Monitoring
document_type: technical_guide
product: nx500
version: "2.0"
published_at: "2026-01-30"
updated_at: "2026-02-05"
target_format: pdf
---

# Optical Transceivers and Digital Optical Monitoring

## Transceiver Types

### SFP, SFP28 and QSFP28

SFP+ modules carry 10 Gbit/s, SFP28 modules carry 25 Gbit/s and QSFP28 modules carry 100 Gbit/s. Short-reach (SR) optics use multimode fibre over tens to hundreds of metres; long-reach (LR) optics use single-mode fibre up to 10 km. Both ends of a link must use compatible wavelengths and fibre types; an SR optic will not link with an LR optic.

## Digital Optical Monitoring

### Reading DOM Values

Digital optical monitoring (DOM), also called digital diagnostics monitoring (DDM), reports transceiver temperature, supply voltage, laser bias current, transmit power and receive power. Display the values with `show interface <name> transceiver detail`. Each value has low and high warning and alarm thresholds defined by the module.

### Interpreting Receive Power

Receive power is expressed in dBm. A typical 10G LR optic transmits between -8.2 and 0.5 dBm and needs at least -14.4 dBm at the receiver. Low receive power indicates loss in the fibre path: dirty connectors, tight bends, bad splices or excessive distance. Very high receive power on a short link with a long-reach optic can saturate the receiver; insert an attenuator.

### Laser Bias Current

A rising laser bias current over weeks while transmit power stays constant indicates an ageing laser that is compensating for reduced efficiency. Replace the optic proactively before it fails.

## Fibre Hygiene

### Cleaning Connectors

Contamination on connector end faces is the most common cause of optical link problems. Inspect every connector with a fibre microscope before insertion and clean it with a one-click cleaner or lint-free wipes and approved solvent. Never look into a fibre or an optic port, because invisible infrared laser light can damage the eye.

### Calculating a Link Budget

The link budget is the transmit power minus the receiver sensitivity. Subtract fibre attenuation (about 0.35 dB per km for single-mode at 1310 nm), connector loss (about 0.5 dB per mated pair) and splice loss (about 0.1 dB per splice). Keep at least 3 dB of margin for ageing and repairs.
