"""Document quality validation run after parsing and normalisation."""
from __future__ import annotations

from dataclasses import dataclass, field

from retrieval_platform.common.schemas import ParsedDocument


@dataclass
class QualityReport:
    source_uri: str
    issues: list[str] = field(default_factory=list)
    fatal: bool = False
    char_count: int = 0
    block_count: int = 0
    heading_count: int = 0

    def add(self, issue: str, fatal: bool = False) -> None:
        self.issues.append(issue)
        self.fatal = self.fatal or fatal


def validate_document(doc: ParsedDocument, *, min_chars: int, required_metadata: list[str],
                      known_hashes: set[str] | None = None, content_hash: str | None = None) -> QualityReport:
    rep = QualityReport(source_uri=doc.source_uri)
    rep.block_count = len(doc.blocks)
    rep.char_count = sum(len(b.text) for b in doc.blocks)
    rep.heading_count = sum(1 for b in doc.blocks if b.type == "heading")
    if rep.block_count == 0:
        rep.add("empty: no text blocks extracted", fatal=True)
    elif rep.char_count < min_chars:
        rep.add(f"near_empty: only {rep.char_count} characters extracted", fatal=True)
    if rep.heading_count == 0 and rep.block_count:
        rep.add("no_headings: structure-aware chunking will fall back to one section")
    missing = [k for k in required_metadata if not doc.metadata.get(k)]
    if missing:
        rep.add(f"missing_metadata: {', '.join(missing)}", fatal="document_id" in missing)
    if known_hashes is not None and content_hash in known_hashes:
        rep.add("duplicate_content: identical content already indexed under another document_id", fatal=True)
    # Replacement characters indicate encoding damage during extraction.
    bad = sum(b.text.count("�") for b in doc.blocks)
    if bad > 5:
        rep.add(f"encoding_damage: {bad} replacement characters")
    return rep
