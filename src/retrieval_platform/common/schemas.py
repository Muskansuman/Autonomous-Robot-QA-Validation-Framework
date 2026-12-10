"""Data contracts shared across ingestion, indexing, retrieval and evaluation."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

BlockType = Literal["heading", "paragraph", "code", "table", "list_item"]


class Block(BaseModel):
    """A structural unit produced by a parser."""
    type: BlockType
    text: str
    level: int = 0                 # heading level (1..6); 0 for non-headings
    page: int | None = None        # 1-based page number for paged formats


class ParsedDocument(BaseModel):
    source_uri: str
    source_format: Literal["pdf", "html", "md"]
    metadata: dict = Field(default_factory=dict)
    blocks: list[Block]


class DocumentRecord(BaseModel):
    document_id: str
    source_uri: str
    title: str
    document_type: str = "unknown"
    product: str = "unknown"
    version: str = "unknown"
    published_at: str | None = None
    updated_at: str | None = None
    content_hash: str              # hash of content + metadata (identifies a document version)
    body_hash: str | None = None   # hash of content only (detects duplicate content across documents)
    status: Literal["active", "superseded", "deleted"] = "active"


class ChunkRecord(BaseModel):
    chunk_id: str
    document_id: str
    text: str
    title: str
    section_path: list[str]
    section_id: str                # stable slug of the section path; used for relevance labels
    page_number: int | None = None
    source_uri: str
    product: str
    version: str
    updated_at: str | None = None
    content_hash: str              # hash of the chunk text
    document_hash: str             # hash of the parent document version
    chunker_version: str
    char_start: int = 0
    char_end: int = 0


class EvidenceItem(BaseModel):
    rank: int
    chunk_id: str
    document_id: str
    title: str
    section: str
    page: int | None
    text: str
    source_uri: str
    document_version: str
    updated_at: str | None
    score: float
    retrieval_sources: list[str]   # which retrievers returned this chunk


class GoldenQuery(BaseModel):
    query_id: str
    query: str
    category: Literal["alarm", "configuration", "procedure", "concept", "error_message", "troubleshooting"]
    query_form: Literal["identifier", "natural_language"]
    difficulty: Literal["easy", "medium", "hard"]
    has_acronym: bool = False
    split: Literal["dev", "test"]
    query_set: Literal["direct", "paraphrase"] = "direct"
    filters: dict = Field(default_factory=dict)
    # Relevance is labelled at section level ("document_id#section_id") so that
    # labels stay valid when the chunking strategy changes. Grade 2 = primary
    # answer, grade 1 = partially relevant / supporting.
    relevant_sections: dict[str, int]
