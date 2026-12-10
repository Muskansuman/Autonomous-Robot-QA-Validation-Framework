# Data

## Sample corpus

`corpus_src/` holds 14 authored Markdown sources with YAML front matter (document_id, title,
document_type, product, version, published_at, updated_at, target_format).
`scripts/build_sample_corpus.py` renders them into `sample_docs/` so that every parser is exercised:

| Format | Documents |
|---|---|
| PDF (reportlab; headings by font size, metadata in the PDF Subject field) | troubleshooting guide v1.2 and v2.0, firmware upgrade, optics, IPsec VPN |
| HTML (with nav/footer boilerplate that the parser must strip) | alarm reference, BGP, VLAN (NX-300), monitoring |
| Markdown | syslog messages, OSPF, QoS, HA/VRRP, security, DHCP/DNS |

The troubleshooting guide v2.0 is derived from v1.2: renamed commands plus a new *Microbursts* section.
This supports version filters and cross-version tests.

**Provenance and licence:** all text was written for this project and describes a fictional product
(the "NX-500 edge router" and "NX-300 switch"). Released under CC0 1.0. No vendor documentation was copied.

## Golden queries

- `golden_queries_v1.src.yaml` holds 110 "direct" queries, written before any retrieval code was evaluated.
- `golden_queries_v2_paraphrase.src.yaml` holds 44 paraphrase / vocabulary-mismatch queries, added after v1
  saturated (see the file header).
- `scripts/build_golden_set.py` validates every label against the parsed corpus and writes
  `golden_queries_v2.jsonl` with a stratified dev/test split.

Relevance is labelled per **section** (`document_id#section-path-slug`) with grades 2 (directly answers)
and 1 (supporting evidence). Section labels stay valid when the chunking strategy changes. See
`docs/evaluation_methodology.md`.
