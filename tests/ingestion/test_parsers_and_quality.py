import pytest

from retrieval_platform.chunking.metadata import build_document_record
from retrieval_platform.ingestion.normalizer import normalize_document
from retrieval_platform.ingestion.parsers import UnsupportedFormatError, parse_file
from retrieval_platform.ingestion.quality import validate_document
from tests.conftest import SAMPLE_DOCS


def test_pdf_parser_headings_pages_metadata():
    d = parse_file(SAMPLE_DOCS / "nx500_troubleshooting_guide_v2.0.pdf")
    headings = [(b.level, b.text) for b in d.blocks if b.type == "heading"]
    assert headings[0] == (1, "NX-500 Edge Router Troubleshooting Guide")
    assert (2, "Packet Loss") in headings and (3, "Microbursts") in headings
    assert d.metadata["document_id"] == "nx500-tsg-v2.0" and d.metadata["version"] == "2.0"
    assert {b.page for b in d.blocks} >= {1, 2}


def test_pdf_code_blocks_detected():
    d = parse_file(SAMPLE_DOCS / "ipsec_vpn_guide.pdf")
    code = [b for b in d.blocks if b.type == "code"]
    assert code and "crypto ikev2 proposal PROP1" in code[0].text


def test_html_parser_strips_boilerplate_and_reads_meta():
    d = parse_file(SAMPLE_DOCS / "nx500_alarm_reference.html")
    text = " ".join(b.text for b in d.blocks)
    assert "Docs home" not in text and "CC0" not in text
    assert d.metadata["document_id"] == "nx500-alarms"
    assert any(b.type == "heading" and b.text.startswith("NX-ALM-2041") for b in d.blocks)


def test_markdown_front_matter_and_code():
    d = parse_file(SAMPLE_DOCS / "ospf_configuration_guide.md")
    assert d.metadata["product"] == "nx500"
    assert any(b.type == "code" and "router ospf 1" in b.text for b in d.blocks)


def test_unsupported_format(tmp_path):
    p = tmp_path / "x.docx"
    p.write_bytes(b"x")
    with pytest.raises(UnsupportedFormatError):
        parse_file(p)


def test_content_hash_stable_and_sensitive(tmp_path):
    src = (SAMPLE_DOCS / "qos_guide.md").read_text()
    a, b = tmp_path / "a.md", tmp_path / "b.md"
    a.write_text(src)
    b.write_text(src.replace("priority percent 20", "priority percent 21"))
    ra = build_document_record(normalize_document(parse_file(a)), "a")
    ra2 = build_document_record(normalize_document(parse_file(a)), "a")
    rb = build_document_record(normalize_document(parse_file(b)), "b")
    assert ra.content_hash == ra2.content_hash != rb.content_hash


def test_quality_flags_near_empty_and_missing_metadata(tmp_path):
    p = tmp_path / "e.md"
    p.write_text("---\ntitle: x\n---\n# X\n\nshort\n")
    rep = validate_document(normalize_document(parse_file(p)), min_chars=200,
                            required_metadata=["document_id", "title"])
    assert rep.fatal
    assert any(i.startswith("near_empty") for i in rep.issues)
    assert any(i.startswith("missing_metadata") for i in rep.issues)
