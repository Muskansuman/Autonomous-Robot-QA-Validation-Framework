"""BM25 keyword index (rank-bm25) over the active chunks.

rank-bm25 has no incremental API, so the index is rebuilt from the metadata store
whenever the active chunk set changes. A rebuilt index is swapped in atomically,
so concurrent readers always see a complete snapshot. Rebuild cost for this
corpus is a few milliseconds; for large corpora swap in a search engine
(OpenSearch/Elasticsearch/Tantivy) behind the same interface.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass

import numpy as np
from rank_bm25 import BM25Okapi

from retrieval_platform.common.schemas import ChunkRecord
from retrieval_platform.common.text import tokenize


@dataclass(frozen=True)
class _Snapshot:
    bm25: BM25Okapi | None
    chunks: list[ChunkRecord]
    fields: dict[str, np.ndarray]


def index_text(c: ChunkRecord) -> str:
    # Title and section path are indexed with the body so headings such as
    # "NX-ALM-2041 Interface Link Down" match even when the body is generic.
    return " ".join([c.title, " ".join(c.section_path), c.text])


class BM25Index:
    def __init__(self, k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self._snap = _Snapshot(None, [], {})
        self._lock = threading.Lock()

    def rebuild(self, chunks: list[ChunkRecord], document_types: dict[str, str] | None = None) -> None:
        document_types = document_types or {}
        if chunks:
            bm25 = BM25Okapi([tokenize(index_text(c)) for c in chunks], k1=self.k1, b=self.b)
        else:
            bm25 = None
        fields = {
            "document_id": np.array([c.document_id for c in chunks]),
            "product": np.array([c.product for c in chunks]),
            "version": np.array([c.version for c in chunks]),
            "document_type": np.array([document_types.get(c.document_id, "unknown") for c in chunks]),
            "document_hash": np.array([c.document_hash for c in chunks]),
        }
        with self._lock:
            self._snap = _Snapshot(bm25, list(chunks), fields)

    def search(self, query: str, limit: int, filters: dict | None = None) -> list[tuple[ChunkRecord, float]]:
        snap = self._snap
        if snap.bm25 is None:
            return []
        q = tokenize(query)
        if not q:
            return []
        scores = snap.bm25.get_scores(q)
        mask = np.ones(len(snap.chunks), dtype=bool)
        for key, value in (filters or {}).items():
            vals = value if isinstance(value, (list, tuple)) else [value]
            mask &= np.isin(snap.fields[key], vals)
        scores = np.where(mask, scores, -np.inf)
        order = np.argsort(-scores)[:limit]
        return [(snap.chunks[i], float(scores[i])) for i in order if scores[i] > 0]

    def __len__(self) -> int:
        return len(self._snap.chunks)
