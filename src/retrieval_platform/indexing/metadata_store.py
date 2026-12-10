"""SQLite store for documents, chunks, jobs and audit events.

The `active_hash` column on documents is the visibility switch used for
controlled replacement: new chunks are written under a new document hash, then
`active_hash` is flipped in a single transaction, then old chunks are removed.
Readers only see chunks whose document_hash equals the document's active_hash,
so a failed update never exposes a mixture of old and new chunks.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from retrieval_platform.common.schemas import ChunkRecord, DocumentRecord

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
  document_id TEXT PRIMARY KEY, source_uri TEXT, title TEXT, product TEXT, version TEXT,
  document_type TEXT, updated_at TEXT, content_hash TEXT, active_hash TEXT, status TEXT,
  indexed_at REAL, record_json TEXT
);
CREATE TABLE IF NOT EXISTS chunks (
  chunk_id TEXT, document_id TEXT, document_hash TEXT, record_json TEXT,
  PRIMARY KEY (chunk_id, document_hash)
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id, document_hash);
CREATE TABLE IF NOT EXISTS jobs (
  job_id TEXT PRIMARY KEY, kind TEXT, status TEXT, document_id TEXT, source_uri TEXT,
  started_at REAL, finished_at REAL, error TEXT, details_json TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, kind TEXT, document_id TEXT, outcome TEXT, details_json TEXT
);
"""


class MetadataStore:
    def __init__(self, path: Path | str = ":memory:"):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.execute("PRAGMA journal_mode=WAL") if self.path != ":memory:" else None
        self._conn.executescript(SCHEMA)
        self._lock = threading.RLock()

    # ------------------------------------------------------------ documents
    def get_document(self, document_id: str) -> dict | None:
        cur = self._conn.execute("SELECT * FROM documents WHERE document_id=?", (document_id,))
        row = cur.fetchone()
        if row is None:
            return None
        return dict(zip([c[0] for c in cur.description], row))

    def upsert_document_pending(self, rec: DocumentRecord) -> None:
        """Insert/update descriptive fields without changing visibility."""
        with self._lock:
            existing = self.get_document(rec.document_id)
            if existing is None:
                self._conn.execute(
                    "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (rec.document_id, rec.source_uri, rec.title, rec.product, rec.version, rec.document_type,
                     rec.updated_at, rec.content_hash, None, "pending", None, rec.model_dump_json()))

    def activate(self, rec: DocumentRecord) -> None:
        """Atomically make `rec.content_hash` the visible version of the document."""
        with self._lock:
            self._conn.execute(
                "UPDATE documents SET source_uri=?, title=?, product=?, version=?, document_type=?, updated_at=?,"
                " content_hash=?, active_hash=?, status='active', indexed_at=?, record_json=? WHERE document_id=?",
                (rec.source_uri, rec.title, rec.product, rec.version, rec.document_type, rec.updated_at,
                 rec.content_hash, rec.content_hash, time.time(), rec.model_dump_json(), rec.document_id))

    def mark_deleted(self, document_id: str) -> None:
        # Keep a tombstone (id + status) only; descriptive fields and content are cleared.
        with self._lock:
            self._conn.execute(
                "UPDATE documents SET status='deleted', active_hash=NULL, title=NULL, record_json=NULL,"
                " source_uri=NULL, indexed_at=? WHERE document_id=?", (time.time(), document_id))

    def drop_pending(self, document_id: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM documents WHERE document_id=? AND status='pending'", (document_id,))

    def active_hashes(self) -> dict[str, str]:
        return dict(self._conn.execute(
            "SELECT document_id, active_hash FROM documents WHERE status='active'").fetchall())

    def list_documents(self, status: str | None = "active") -> list[dict]:
        q = "SELECT * FROM documents" + (" WHERE status=?" if status else "")
        cur = self._conn.execute(q, (status,) if status else ())
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    # --------------------------------------------------------------- chunks
    def put_chunks(self, chunks: list[ChunkRecord]) -> None:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                self._conn.executemany(
                    "INSERT OR REPLACE INTO chunks VALUES (?,?,?,?)",
                    [(c.chunk_id, c.document_id, c.document_hash, c.model_dump_json()) for c in chunks])
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def delete_chunks(self, document_id: str, keep_hash: str | None = None) -> int:
        with self._lock:
            if keep_hash is None:
                cur = self._conn.execute("DELETE FROM chunks WHERE document_id=?", (document_id,))
            else:
                cur = self._conn.execute("DELETE FROM chunks WHERE document_id=? AND document_hash!=?",
                                         (document_id, keep_hash))
            return cur.rowcount

    def delete_chunks_with_hash(self, document_id: str, document_hash: str) -> int:
        with self._lock:
            return self._conn.execute("DELETE FROM chunks WHERE document_id=? AND document_hash=?",
                                      (document_id, document_hash)).rowcount

    def active_chunks(self) -> list[ChunkRecord]:
        rows = self._conn.execute(
            "SELECT c.record_json FROM chunks c JOIN documents d ON c.document_id=d.document_id"
            " AND c.document_hash=d.active_hash WHERE d.status='active' ORDER BY c.chunk_id").fetchall()
        return [ChunkRecord.model_validate_json(r[0]) for r in rows]

    def chunk_counts(self) -> dict:
        total = self._conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        active = self._conn.execute(
            "SELECT COUNT(*) FROM chunks c JOIN documents d ON c.document_id=d.document_id"
            " AND c.document_hash=d.active_hash WHERE d.status='active'").fetchone()[0]
        return {"total_rows": total, "active": active, "orphaned": total - active}

    # ------------------------------------------------------------ jobs/audit
    def start_job(self, kind: str, document_id: str | None, source_uri: str | None) -> str:
        job_id = "job-" + uuid.uuid4().hex[:12]
        self._conn.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",
                           (job_id, kind, "running", document_id, source_uri, time.time(), None, None, "{}"))
        return job_id

    def finish_job(self, job_id: str, status: str, document_id: str | None = None,
                   error: str | None = None, details: dict | None = None) -> None:
        self._conn.execute(
            "UPDATE jobs SET status=?, finished_at=?, error=?, details_json=?,"
            " document_id=COALESCE(?, document_id) WHERE job_id=?",
            (status, time.time(), error, json.dumps(details or {}, default=str), document_id, job_id))

    def get_job(self, job_id: str) -> dict | None:
        cur = self._conn.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,))
        row = cur.fetchone()
        if not row:
            return None
        d = dict(zip([c[0] for c in cur.description], row))
        d["details"] = json.loads(d.pop("details_json") or "{}")
        return d

    def job_summary(self) -> dict:
        rows = self._conn.execute("SELECT status, COUNT(*) FROM jobs GROUP BY status").fetchall()
        last_ok = self._conn.execute(
            "SELECT MAX(finished_at) FROM jobs WHERE kind='ingest' AND status IN ('succeeded','skipped_unchanged')"
        ).fetchone()[0]
        return {"by_status": dict(rows), "last_successful_ingestion": last_ok}

    def record_event(self, kind: str, document_id: str | None, outcome: str, details: dict | None = None) -> None:
        self._conn.execute("INSERT INTO events (ts, kind, document_id, outcome, details_json) VALUES (?,?,?,?,?)",
                           (time.time(), kind, document_id, outcome, json.dumps(details or {}, default=str)))

    def events(self, limit: int = 100) -> list[dict]:
        cur = self._conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
