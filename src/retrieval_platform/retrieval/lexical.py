"""BM25 retrieval over the keyword index (which only contains active chunks)."""
from __future__ import annotations

from retrieval_platform.indexing.index_manager import IndexManager


def lexical_search(im: IndexManager, query: str, limit: int, filters: dict | None = None) -> list[tuple[str, float]]:
    return [(c.chunk_id, s) for c, s in im.keyword.search(query, limit, filters)]
