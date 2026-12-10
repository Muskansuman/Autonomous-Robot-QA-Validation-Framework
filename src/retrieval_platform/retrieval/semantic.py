"""Dense retrieval over the vector store, restricted to visible (active) chunks."""
from __future__ import annotations

import numpy as np

from retrieval_platform.indexing.index_manager import IndexManager


def semantic_search(im: IndexManager, query_vec: np.ndarray, limit: int, filters: dict | None = None
                    ) -> list[tuple[str, float]]:
    # Over-fetch slightly so that staged/orphaned points filtered out below do not
    # shrink the candidate list.
    hits = im.vectors.search(query_vec, limit * 2, filters)
    out = [(cid, score) for cid, dh, score in hits if im.is_visible(cid, dh)]
    return out[:limit]
