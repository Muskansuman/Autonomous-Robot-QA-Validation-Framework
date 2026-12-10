from retrieval_platform.chunking.chunker import FixedChunker, StructureChunker, split_sections
from retrieval_platform.chunking.metadata import build_document_record
from retrieval_platform.common.schemas import Block, ParsedDocument
from retrieval_platform.ingestion.normalizer import normalize_document
from retrieval_platform.ingestion.parsers import parse_file
from tests.conftest import SAMPLE_DOCS


def _doc(blocks):
    return ParsedDocument(source_uri="x.md", source_format="md",
                          metadata={"document_id": "d1", "title": "T", "product": "p", "version": "1"},
                          blocks=blocks)


def test_split_sections_builds_heading_paths():
    d = _doc([Block(type="heading", text="T", level=1), Block(type="heading", text="A", level=2),
              Block(type="paragraph", text="a"), Block(type="heading", text="B", level=3),
              Block(type="paragraph", text="b"), Block(type="heading", text="C", level=2),
              Block(type="paragraph", text="c")])
    assert [s.path for s in split_sections(d)] == [["A"], ["A", "B"], ["C"]]
    assert split_sections(d)[1].section_id == "a/b"


def test_structure_chunker_splits_long_sections_and_keeps_provenance():
    paras = [Block(type="paragraph", text=("word " * 60).strip(), page=3) for _ in range(6)]
    d = _doc([Block(type="heading", text="Sec", level=2), *paras])
    rec = build_document_record(d, "x.md")
    chunks = StructureChunker(max_chars=700, min_chars=50).chunk(d, rec)
    assert len(chunks) >= 2
    assert all(len(c.text) < 900 for c in chunks)
    assert [c.chunk_id for c in chunks] == [f"d1:sec:chunk-{i:03d}" for i in range(1, len(chunks) + 1)]
    c = chunks[0]
    assert c.text.startswith("T > Sec\n") and c.page_number == 3 and c.document_hash == rec.content_hash
    assert c.source_uri == "x.md" and c.chunker_version == "structure-v1"


def test_fixed_chunker_overlap_and_section_attribution():
    d = normalize_document(parse_file(SAMPLE_DOCS / "nx500_alarm_reference.html"))
    rec = build_document_record(d, "a.html")
    chunks = FixedChunker(500, 100).chunk(d, rec)
    assert len(chunks) > 5
    for a, b in zip(chunks, chunks[1:]):
        assert b.char_start < a.char_end  # windows overlap
    assert {c.section_id for c in chunks} <= {s.section_id for s in split_sections(d)}


def test_every_chunk_has_provenance():
    for p in SAMPLE_DOCS.iterdir():
        d = normalize_document(parse_file(p))
        rec = build_document_record(d, p.name)
        for c in StructureChunker().chunk(d, rec):
            assert c.document_id and c.source_uri and c.section_path and c.content_hash.startswith("sha256:")
