"""Discovery, parsing, normalisation, validation and chunking of one source file."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from retrieval_platform.chunking.metadata import build_document_record
from retrieval_platform.common.schemas import ChunkRecord, DocumentRecord, ParsedDocument
from retrieval_platform.ingestion.normalizer import normalize_document
from retrieval_platform.ingestion.parsers import parse_file
from retrieval_platform.ingestion.quality import QualityReport, validate_document


class IngestionRejected(Exception):
    def __init__(self, reason: str, report: QualityReport | None = None):
        super().__init__(reason)
        self.reason, self.report = reason, report


@dataclass
class PreparedDocument:
    parsed: ParsedDocument
    record: DocumentRecord
    chunks: list[ChunkRecord]
    quality: QualityReport


def discover(source_dir: Path, allowed_extensions: list[str]) -> list[Path]:
    """Approved sources are files with allowed extensions under the configured directory."""
    allowed = {e.lower() for e in allowed_extensions}
    return sorted(p for p in Path(source_dir).rglob("*") if p.is_file() and p.suffix.lower() in allowed)


def source_reference(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return path.name


def prepare_document(path: Path, *, ingestion_cfg: dict, chunker, root: Path,
                     known_body_hashes: dict[str, str] | None = None) -> PreparedDocument:
    path = Path(path)
    if path.suffix.lower() not in {e.lower() for e in ingestion_cfg["allowed_extensions"]}:
        raise IngestionRejected(f"unsupported_format: {path.suffix}")
    size = path.stat().st_size
    if size > ingestion_cfg["max_file_bytes"]:
        raise IngestionRejected(f"file_too_large: {size} bytes")
    try:
        parsed = normalize_document(parse_file(path))
    except Exception as exc:  # corrupt or unreadable source
        raise IngestionRejected(f"parse_failed: {type(exc).__name__}: {exc}") from exc

    uri = source_reference(path, root)
    record = build_document_record(parsed, uri) if parsed.metadata.get("document_id") else None
    dup_hashes = None
    if record and known_body_hashes:
        dup_hashes = {h for doc_id, h in known_body_hashes.items() if doc_id != record.document_id}
    report = validate_document(parsed, min_chars=ingestion_cfg["min_document_chars"],
                               required_metadata=ingestion_cfg["required_metadata"],
                               known_hashes=dup_hashes, content_hash=record.body_hash if record else None)
    if report.fatal or record is None:
        raise IngestionRejected("quality_check_failed: " + "; ".join(report.issues), report)
    chunks = chunker.chunk(parsed, record)
    if not chunks:
        raise IngestionRejected("no_chunks_produced", report)
    return PreparedDocument(parsed, record, chunks, report)
