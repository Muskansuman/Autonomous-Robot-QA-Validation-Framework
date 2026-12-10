"""Vector store backed by Qdrant (embedded local mode, or a Qdrant server URL).

Embedded local mode is not safe for concurrent reads and writes (found by the
concurrent update test: a search can observe a resized deletion mask), so every
call is serialised with a lock in local mode. Server mode is left unlocked.

Point IDs are derived from (chunk_id, document_hash) so two versions of the same
chunk can coexist during a controlled replacement. Provenance lives in the
payload and in the metadata store; Qdrant IDs are never the only record.
"""
from __future__ import annotations

import contextlib
import threading
import uuid

import numpy as np
from qdrant_client import QdrantClient, models

from retrieval_platform.common.schemas import ChunkRecord

FILTERABLE = ("document_id", "product", "version", "document_type", "document_hash")
_NS = uuid.UUID("6f1c2b1e-8d4a-4c55-9a0e-3b7c1d2e4f50")


def point_id(chunk_id: str, document_hash: str) -> str:
    return str(uuid.uuid5(_NS, f"{chunk_id}|{document_hash}"))


def build_filter(filters: dict | None) -> models.Filter | None:
    if not filters:
        return None
    must = []
    for key, value in filters.items():
        if key not in FILTERABLE:
            raise ValueError(f"unsupported filter field: {key}")
        if isinstance(value, (list, tuple)):
            must.append(models.FieldCondition(key=key, match=models.MatchAny(any=list(value))))
        else:
            must.append(models.FieldCondition(key=key, match=models.MatchValue(value=value)))
    return models.Filter(must=must)


class QdrantVectorStore:
    def __init__(self, dim: int, path: str | None = None, url: str | None = None, collection: str = "chunks"):
        self._lock = contextlib.nullcontext() if url else threading.Lock()
        if url:
            self.client = QdrantClient(url=url)
        else:
            self.client = QdrantClient(path=path) if path else QdrantClient(location=":memory:")
        self.collection, self.dim = collection, dim
        if not self.client.collection_exists(collection):
            self.client.create_collection(
                collection, vectors_config=models.VectorParams(size=dim, distance=models.Distance.COSINE))

    def upsert(self, chunks: list[ChunkRecord], vectors: np.ndarray, document_type: str = "unknown") -> None:
        points = [
            models.PointStruct(
                id=point_id(c.chunk_id, c.document_hash), vector=v.tolist(),
                payload={"chunk_id": c.chunk_id, "document_id": c.document_id, "product": c.product,
                         "version": c.version, "document_type": document_type, "document_hash": c.document_hash})
            for c, v in zip(chunks, vectors)
        ]
        with self._lock:
            self.client.upsert(self.collection, points=points, wait=True)

    def search(self, vector: np.ndarray, limit: int, filters: dict | None = None) -> list[tuple[str, str, float]]:
        with self._lock:
            res = self.client.query_points(self.collection, query=vector.tolist(), limit=limit,
                                           query_filter=build_filter(filters), with_payload=True)
        return [(p.payload["chunk_id"], p.payload["document_hash"], float(p.score)) for p in res.points]

    def delete_document(self, document_id: str, document_hash: str | None = None, keep_hash: str | None = None) -> None:
        must = [models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))]
        must_not = []
        if document_hash:
            must.append(models.FieldCondition(key="document_hash", match=models.MatchValue(value=document_hash)))
        if keep_hash:
            must_not.append(models.FieldCondition(key="document_hash", match=models.MatchValue(value=keep_hash)))
        with self._lock:
            self.client.delete(self.collection, points_selector=models.FilterSelector(
                filter=models.Filter(must=must, must_not=must_not or None)), wait=True)

    def count(self, filters: dict | None = None) -> int:
        with self._lock:
            return self.client.count(self.collection, count_filter=build_filter(filters), exact=True).count

    def close(self) -> None:
        self.client.close()
