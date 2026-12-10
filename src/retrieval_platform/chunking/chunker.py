"""Two chunking strategies with full provenance.

* StructureChunker: one chunk per section (heading path), split on block
  boundaries when a section exceeds max_chars. Each chunk is prefixed with its
  heading context ("Title > Section > Subsection").
* FixedChunker: fixed-size character windows with overlap over the whole
  document, snapped to word boundaries. Each chunk is attributed to the section
  it overlaps most, so section-level relevance labels still apply.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from retrieval_platform.chunking.metadata import section_id_for
from retrieval_platform.common.config import sha256_text
from retrieval_platform.common.schemas import Block, ChunkRecord, DocumentRecord, ParsedDocument


@dataclass
class Section:
    path: list[str]
    blocks: list[Block] = field(default_factory=list)

    @property
    def section_id(self) -> str:
        return section_id_for(self.path)


def split_sections(doc: ParsedDocument) -> list[Section]:
    """Group content blocks under their heading path. The level-1 heading is the
    document title and is not part of the section path."""
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []
    current = Section(path=[])
    for b in doc.blocks:
        if b.type == "heading":
            if b.level == 1:
                continue
            if current.blocks:
                sections.append(current)
            while stack and stack[-1][0] >= b.level:
                stack.pop()
            stack.append((b.level, b.text))
            current = Section(path=[t for _, t in stack])
        else:
            current.blocks.append(b)
    if current.blocks:
        sections.append(current)
    return sections


def _block_text(b: Block) -> str:
    if b.type == "code":
        return "```\n" + b.text + "\n```"
    if b.type == "list_item":
        return "- " + b.text
    return b.text


def _make_chunk(doc_rec: DocumentRecord, chunk_id: str, text: str, section: Section,
                page: int | None, chunker_version: str, start: int, end: int) -> ChunkRecord:
    return ChunkRecord(
        chunk_id=chunk_id, document_id=doc_rec.document_id, text=text, title=doc_rec.title,
        section_path=section.path, section_id=section.section_id, page_number=page,
        source_uri=doc_rec.source_uri, product=doc_rec.product, version=doc_rec.version,
        updated_at=doc_rec.updated_at, content_hash=sha256_text(text),
        document_hash=doc_rec.content_hash, chunker_version=chunker_version,
        char_start=start, char_end=end,
    )


class StructureChunker:
    def __init__(self, max_chars: int = 1200, min_chars: int = 120, include_heading_context: bool = True,
                 version: str = "structure-v1"):
        self.max_chars, self.min_chars = max_chars, min_chars
        self.include_heading_context, self.version = include_heading_context, version

    def chunk(self, doc: ParsedDocument, doc_rec: DocumentRecord) -> list[ChunkRecord]:
        chunks: list[ChunkRecord] = []
        offset = 0
        for section in split_sections(doc):
            groups: list[list[Block]] = [[]]
            size = 0
            for b in section.blocks:
                t = len(_block_text(b))
                if groups[-1] and size + t > self.max_chars:
                    groups.append([]); size = 0
                groups[-1].append(b); size += t + 2
            if len(groups) > 1 and sum(len(_block_text(b)) for b in groups[-1]) < self.min_chars:
                tail = groups.pop(); groups[-1].extend(tail)
            prefix = " > ".join([doc_rec.title, *section.path]) + "\n" if self.include_heading_context else ""
            for n, group in enumerate(groups, start=1):
                body = "\n\n".join(_block_text(b) for b in group)
                text = prefix + body
                chunk_id = f"{doc_rec.document_id}:{section.section_id}:chunk-{n:03d}"
                page = next((b.page for b in group if b.page is not None), None)
                chunks.append(_make_chunk(doc_rec, chunk_id, text, section, page, self.version,
                                          offset, offset + len(body)))
                offset += len(body) + 2
        return chunks


class FixedChunker:
    def __init__(self, size_chars: int = 800, overlap_chars: int = 200, version: str = "fixed-v1"):
        if overlap_chars >= size_chars:
            raise ValueError("overlap must be smaller than chunk size")
        self.size, self.overlap, self.version = size_chars, overlap_chars, version

    def chunk(self, doc: ParsedDocument, doc_rec: DocumentRecord) -> list[ChunkRecord]:
        # Linearise the document (headings included as plain lines) and record spans.
        parts: list[str] = []
        spans: list[tuple[int, int, Section, int | None]] = []
        pos = 0
        for section in split_sections(doc):
            header = section.path[-1] if section.path else doc_rec.title
            body = header + "\n" + "\n".join(_block_text(b) for b in section.blocks)
            page = next((b.page for b in section.blocks if b.page is not None), None)
            spans.append((pos, pos + len(body), section, page))
            parts.append(body); pos += len(body) + 1
        full = "\n".join(parts)
        chunks: list[ChunkRecord] = []
        start, n = 0, 0
        while start < len(full):
            end = min(len(full), start + self.size)
            if end < len(full):
                ws = full.rfind(" ", start + self.size // 2, end)
                end = ws if ws > 0 else end
            text = full[start:end].strip()
            if text:
                best = max(spans, key=lambda s: max(0, min(end, s[1]) - max(start, s[0])))
                n += 1
                chunks.append(_make_chunk(doc_rec, f"{doc_rec.document_id}:fixed:chunk-{n:04d}", text,
                                          best[2], best[3], self.version, start, end))
            if end >= len(full):
                break
            nxt = end - self.overlap
            sp = full.find(" ", nxt)
            start = sp + 1 if 0 <= sp < end else nxt
        return chunks


def make_chunker(strategy: str, cfg: dict):
    if strategy == "structure":
        c = cfg["structure"]
        return StructureChunker(c["max_chars"], c["min_chars"], c["include_heading_context"], c["version"])
    if strategy == "fixed":
        c = cfg["fixed"]
        return FixedChunker(c["size_chars"], c["overlap_chars"], c["version"])
    raise ValueError(f"unknown chunking strategy {strategy}")
