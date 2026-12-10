"""Evidence packaging: every result carries traceable provenance."""
from __future__ import annotations

from retrieval_platform.common.schemas import ChunkRecord, EvidenceItem


def _strip_heading_prefix(c: ChunkRecord) -> str:
    # Structure-aware chunks are indexed with a "Title > Section" prefix line;
    # the passage returned to clients is the body only (the section is a separate field).
    first, _, rest = c.text.partition("\n")
    if rest and first.startswith(c.title + " >"):
        return rest
    return c.text


def package(ranked: list[tuple[ChunkRecord, float, list[str]]], top_k: int) -> tuple[list[EvidenceItem], int]:
    """Returns (evidence, dropped_without_provenance)."""
    items: list[EvidenceItem] = []
    dropped = 0
    for chunk, score, sources in ranked:
        if len(items) >= top_k:
            break
        if not chunk.source_uri or not chunk.document_id:
            dropped += 1  # never present a passage whose source cannot be established
            continue
        items.append(EvidenceItem(
            rank=len(items) + 1, chunk_id=chunk.chunk_id, document_id=chunk.document_id, title=chunk.title,
            section=" / ".join(chunk.section_path), page=chunk.page_number, text=_strip_heading_prefix(chunk),
            source_uri=chunk.source_uri, document_version=chunk.version, updated_at=chunk.updated_at,
            score=round(float(score), 6), retrieval_sources=sorted(set(sources))))
    return items, dropped
