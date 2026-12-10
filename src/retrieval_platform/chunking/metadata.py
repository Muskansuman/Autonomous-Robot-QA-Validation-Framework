"""Metadata extraction: build the DocumentRecord and stable section identifiers."""
from __future__ import annotations

import re

from retrieval_platform.common.config import sha256_text
from retrieval_platform.common.schemas import DocumentRecord, ParsedDocument


def slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-") or "section"


def section_id_for(path: list[str]) -> str:
    return "/".join(slugify(p) for p in path) if path else "_root"


def canonical_text(doc: ParsedDocument) -> str:
    """Text used for content hashing: block types and text only, independent of
    page layout, so re-exporting the same content gives the same hash."""
    return "\n".join(f"{b.type}:{b.level}:{b.text}" for b in doc.blocks)


def build_document_record(doc: ParsedDocument, source_uri: str) -> DocumentRecord:
    md = doc.metadata
    return DocumentRecord(
        document_id=str(md["document_id"]),
        source_uri=source_uri,
        title=str(md.get("title", "untitled")),
        document_type=str(md.get("document_type", "unknown")),
        product=str(md.get("product", "unknown")),
        version=str(md.get("version", "unknown")),
        published_at=str(md["published_at"]) if md.get("published_at") else None,
        updated_at=str(md["updated_at"]) if md.get("updated_at") else None,
        content_hash=sha256_text(canonical_text(doc) + repr(sorted((k, str(v)) for k, v in md.items()
                                                                     if k not in ("page_count",)))),
        body_hash=sha256_text(canonical_text(doc)),
    )
