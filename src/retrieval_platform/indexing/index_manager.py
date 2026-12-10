"""Index lifecycle: initial build, idempotent upserts, controlled replacement,
authorised deletion, verification and health statistics.

Update protocol (per document):
  1. prepare (parse, normalise, validate, chunk) - no index writes yet
  2. compare content hash with the active version -> skip if unchanged
  3. reject versions older than the active version (out-of-order events)
  4. stage: embed and write new chunks under the new document hash (invisible)
  5. activate: flip documents.active_hash in one SQLite transaction
  6. garbage-collect chunks of the superseded version
  7. verify counts and a sample retrieval; record job + audit event
A failure in 4 rolls back the staged chunks; a failure in 6 leaves invisible
orphans that `gc_orphans()` removes later. Readers never see a mixed version.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from retrieval_platform.chunking.chunker import make_chunker
from retrieval_platform.common.config import config_fingerprint
from retrieval_platform.common.schemas import ChunkRecord
from retrieval_platform.embeddings.encoder import BaseEncoder
from retrieval_platform.indexing.keyword_index import BM25Index
from retrieval_platform.indexing.metadata_store import MetadataStore
from retrieval_platform.indexing.vector_store import QdrantVectorStore
from retrieval_platform.ingestion.pipeline import IngestionRejected, PreparedDocument, discover, prepare_document


class InjectedFault(RuntimeError):
    """Raised by test fault hooks to simulate dependency failures."""


class IndexManager:
    def __init__(self, *, encoder: BaseEncoder, settings: dict, root: Path, storage_dir: Path | None = None,
                 chunking_strategy: str | None = None, fault_hook: Callable[[str], None] | None = None):
        self.settings, self.root = settings, Path(root)
        self.encoder = encoder
        self.chunking_strategy = chunking_strategy or settings["chunking"]["default_strategy"]
        self.chunker = make_chunker(self.chunking_strategy, settings["chunking"])
        storage_dir = Path(storage_dir) if storage_dir else None
        self.meta = MetadataStore(storage_dir / "metadata.sqlite" if storage_dir else ":memory:")
        self._vector_path = str(storage_dir / "qdrant") if storage_dir else None
        self.vectors: QdrantVectorStore | None = None
        if encoder.dim:  # encoders that must be fitted first (LSA) get their store after fitting
            self._open_vector_store()
        kw = settings["retrieval"]["keyword"]
        self.keyword = BM25Index(kw["k1"], kw["b"])
        self.fault_hook = fault_hook or (lambda stage: None)
        self._write_lock = threading.RLock()
        self._active_hashes: dict[str, str] = {}
        self._chunk_cache: dict[str, ChunkRecord] = {}
        self.index_version = config_fingerprint({
            "encoder": encoder.model_id, "chunker": self.chunker.version,
            "bm25": kw, "strategy": self.chunking_strategy})
        self._refresh_read_views()

    def _open_vector_store(self) -> None:
        self.vectors = QdrantVectorStore(self.encoder.dim, path=self._vector_path,
                                         collection=self.settings["retrieval"]["vector_store"]["collection"])

    # ----------------------------------------------------------- read views
    def _refresh_read_views(self) -> None:
        chunks = self.meta.active_chunks()
        doc_types = {d["document_id"]: d["document_type"] for d in self.meta.list_documents("active")}
        self.keyword.rebuild(chunks, doc_types)
        self._chunk_cache = {c.chunk_id: c for c in chunks}
        self._active_hashes = self.meta.active_hashes()

    def is_visible(self, chunk_id: str, document_hash: str) -> bool:
        c = self._chunk_cache.get(chunk_id)
        return c is not None and c.document_hash == document_hash \
            and self._active_hashes.get(c.document_id) == document_hash

    def get_chunk(self, chunk_id: str) -> ChunkRecord | None:
        return self._chunk_cache.get(chunk_id)

    def active_chunks(self) -> list[ChunkRecord]:
        return list(self._chunk_cache.values())

    # ---------------------------------------------------------------- build
    def build_from_directory(self, source_dir: Path, fit_encoder: bool = True) -> list[dict]:
        """Initial build. Prepares every document first so the encoder can be fitted
        on the whole corpus, then indexes each document through the normal path."""
        paths = discover(source_dir, self.settings["ingestion"]["allowed_extensions"])
        prepared: list[tuple[Path, PreparedDocument | None, str | None]] = []
        for p in paths:
            try:
                prepared.append((p, self._prepare(p), None))
            except IngestionRejected as exc:
                prepared.append((p, None, exc.reason))
        if fit_encoder:
            texts = [c.text for _, prep, _ in prepared if prep for c in prep.chunks]
            self.encoder.fit(texts)
            if self.vectors is None:
                self._open_vector_store()
            self.index_version = config_fingerprint({"encoder": self.encoder.model_id,
                                                     "chunker": self.chunker.version,
                                                     "strategy": self.chunking_strategy})
        results = []
        for p, prep, err in prepared:
            if err:
                job = self.meta.start_job("ingest", None, str(p))
                self.meta.finish_job(job, "rejected", error=err)
                results.append({"job_id": job, "source": str(p), "status": "rejected", "error": err})
            else:
                results.append(self._index_prepared(p, prep))
        return results

    def _prepare(self, path: Path) -> PreparedDocument:
        known = {}
        for d in self.meta.list_documents("active"):
            if d["record_json"]:
                import json
                bh = json.loads(d["record_json"]).get("body_hash")
                if bh:
                    known[d["document_id"]] = bh
        return prepare_document(path, ingestion_cfg=self.settings["ingestion"], chunker=self.chunker,
                                root=self.root, known_body_hashes=known)

    # --------------------------------------------------------------- upsert
    def ingest_file(self, path: Path) -> dict:
        job = None
        try:
            self.fault_hook("parse")
            prep = self._prepare(Path(path))
        except (IngestionRejected, InjectedFault) as exc:
            job = self.meta.start_job("ingest", None, str(path))
            reason = exc.reason if isinstance(exc, IngestionRejected) else f"parse_failed: {exc}"
            self.meta.finish_job(job, "rejected" if isinstance(exc, IngestionRejected) else "failed", error=reason)
            return {"job_id": job, "source": str(path), "status": "rejected", "error": reason}
        return self._index_prepared(Path(path), prep)

    def _index_prepared(self, path: Path, prep: PreparedDocument) -> dict:
        rec, chunks = prep.record, prep.chunks
        if self.vectors is None:
            raise RuntimeError("encoder is not fitted; run build_from_directory first")
        job = self.meta.start_job("ingest", rec.document_id, str(path))
        t0 = time.perf_counter()
        with self._write_lock:
            existing = self.meta.get_document(rec.document_id)
            if existing and existing["status"] == "active":
                if existing["active_hash"] == rec.content_hash:
                    self.meta.finish_job(job, "skipped_unchanged", rec.document_id)
                    self.meta.record_event("ingest", rec.document_id, "skipped_unchanged")
                    return {"job_id": job, "document_id": rec.document_id, "status": "skipped_unchanged"}
                if existing["updated_at"] and rec.updated_at and rec.updated_at < existing["updated_at"]:
                    err = f"stale_version: incoming updated_at {rec.updated_at} < indexed {existing['updated_at']}"
                    self.meta.finish_job(job, "rejected", rec.document_id, error=err)
                    self.meta.record_event("ingest", rec.document_id, "rejected_stale")
                    return {"job_id": job, "document_id": rec.document_id, "status": "rejected", "error": err}
            previous_hash = existing["active_hash"] if existing else None
            self.meta.upsert_document_pending(rec)
            try:
                # ---- stage (invisible until activation)
                self.fault_hook("embed")
                vecs = self.encoder.encode([c.text for c in chunks])
                self.fault_hook("vector_upsert")
                self.vectors.upsert(chunks, vecs, rec.document_type)
                self.fault_hook("chunk_store")
                self.meta.put_chunks(chunks)
                self.fault_hook("activate")
                # ---- activate (single transaction)
                self.meta.activate(rec)
            except Exception as exc:
                # roll back staged writes for this hash only; the previous version stays visible
                self.vectors.delete_document(rec.document_id, document_hash=rec.content_hash)
                self.meta.delete_chunks_with_hash(rec.document_id, rec.content_hash)
                if previous_hash is None:
                    self.meta.drop_pending(rec.document_id)
                self.meta.finish_job(job, "failed", rec.document_id, error=f"{type(exc).__name__}: {exc}")
                self.meta.record_event("ingest", rec.document_id, "failed_rolled_back", {"stage_error": str(exc)})
                return {"job_id": job, "document_id": rec.document_id, "status": "failed", "error": str(exc)}
            gc_error = None
            try:
                self.fault_hook("gc")
                self.vectors.delete_document(rec.document_id, keep_hash=rec.content_hash)
                self.meta.delete_chunks(rec.document_id, keep_hash=rec.content_hash)
            except Exception as exc:  # orphans are invisible; gc_orphans() cleans up later
                gc_error = str(exc)
            self._refresh_read_views()
            verification = self.verify_document(rec.document_id, expected_chunks=len(chunks), sample=chunks[0])
        status = "succeeded" if verification["ok"] else "verification_failed"
        details = {"chunks": len(chunks), "previous_hash": previous_hash, "new_hash": rec.content_hash,
                   "quality_issues": prep.quality.issues, "verification": verification,
                   "gc_error": gc_error, "seconds": round(time.perf_counter() - t0, 4),
                   "encoder": self.encoder.model_id, "chunker": self.chunker.version}
        self.meta.finish_job(job, status, rec.document_id, details=details)
        self.meta.record_event("ingest", rec.document_id, "updated" if previous_hash else "added",
                               {"chunks": len(chunks)})
        return {"job_id": job, "document_id": rec.document_id, "status": status,
                "action": "updated" if previous_hash else "added", **details}

    # --------------------------------------------------------------- delete
    def delete_document(self, document_id: str) -> dict:
        with self._write_lock:
            existing = self.meta.get_document(document_id)
            if not existing or existing["status"] != "active":
                return {"document_id": document_id, "status": "not_found"}
            job = self.meta.start_job("delete", document_id, None)
            # Capture probe texts in memory only, to verify non-retrievability afterwards.
            probes = [c.text for c in self._chunk_cache.values() if c.document_id == document_id][:3]
            self.vectors.delete_document(document_id)
            removed = self.meta.delete_chunks(document_id)
            self.meta.mark_deleted(document_id)
            self._refresh_read_views()
            leaked = []
            for text in probes:
                v = self.encoder.encode([text])[0]
                hits = self.vectors.search(v, 5)
                leaked += [cid for cid, _, _ in hits if cid.startswith(document_id + ":")]
                leaked += [c.chunk_id for c, _ in self.keyword.search(text, 5) if c.document_id == document_id]
            ok = (self.vectors.count({"document_id": document_id}) == 0 and not leaked)
            details = {"chunk_rows_removed": removed, "verified_not_retrievable": ok}
            self.meta.finish_job(job, "succeeded" if ok else "verification_failed", details=details)
            self.meta.record_event("delete", document_id, "deleted" if ok else "verification_failed", details)
            return {"job_id": job, "document_id": document_id, "status": "deleted" if ok else "verification_failed",
                    **details}

    def reindex_document(self, document_id: str) -> dict:
        doc = self.meta.get_document(document_id)
        if not doc or doc["status"] != "active":
            return {"document_id": document_id, "status": "not_found"}
        return self.ingest_file(self.root / doc["source_uri"])

    # ---------------------------------------------------------- verification
    def verify_document(self, document_id: str, expected_chunks: int, sample: ChunkRecord) -> dict:
        active_hash = self._active_hashes.get(document_id)
        n_vec = self.vectors.count({"document_id": document_id, "document_hash": active_hash})
        n_meta = sum(1 for c in self._chunk_cache.values() if c.document_id == document_id)
        hits = self.vectors.search(self.encoder.encode([sample.text])[0], 3, {"document_id": document_id})
        sample_ok = any(cid == sample.chunk_id for cid, _, _ in hits)
        return {"ok": n_vec == expected_chunks and n_meta == expected_chunks and sample_ok,
                "vector_count": n_vec, "chunk_store_count": n_meta, "expected": expected_chunks,
                "sample_retrieval_ok": sample_ok}

    def gc_orphans(self) -> dict:
        removed = 0
        with self._write_lock:
            for doc_id, h in self.meta.active_hashes().items():
                self.vectors.delete_document(doc_id, keep_hash=h)
                removed += self.meta.delete_chunks(doc_id, keep_hash=h)
        return {"orphan_chunk_rows_removed": removed}

    # --------------------------------------------------------------- health
    def stats(self) -> dict:
        docs = self.meta.list_documents("active")
        counts = self.meta.chunk_counts()
        jobs = self.meta.job_summary()
        hashes = [c.content_hash for c in self._chunk_cache.values()]
        last = jobs["last_successful_ingestion"]
        newest_source = max((d["updated_at"] or "" for d in docs), default=None)
        return {
            "index_version": self.index_version,
            "encoder": self.encoder.model_id,
            "chunker": self.chunker.version,
            "active_documents": len(docs),
            "deleted_documents": len(self.meta.list_documents("deleted")),
            "active_chunks": counts["active"],
            "orphan_chunk_rows": counts["orphaned"],
            "vector_points": self.vectors.count(),
            "keyword_index_size": len(self.keyword),
            "duplicate_chunk_texts": len(hashes) - len(set(hashes)),
            "jobs": jobs["by_status"],
            "last_successful_ingestion_unix": last,
            "seconds_since_last_ingestion": round(time.time() - last, 1) if last else None,
            "newest_source_updated_at": newest_source,
            "vector_keyword_consistent": self.vectors.count() - counts["orphaned"] == len(self.keyword),
        }

    def encode_query(self, text: str) -> np.ndarray:
        return self.encoder.encode([text])[0]
