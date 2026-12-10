"""Liveness and readiness checks."""
from __future__ import annotations

import time

from retrieval_platform.indexing.index_manager import IndexManager


def readiness(im: IndexManager | None, reranker_loaded: bool) -> dict:
    checks = {}
    if im is None:
        return {"ready": False, "checks": {"index_manager": "not initialised"}}
    try:
        checks["vector_store"] = "ok" if im.vectors is not None and im.vectors.count() >= 0 else "missing"
    except Exception as exc:  # dependency failure
        checks["vector_store"] = f"error: {type(exc).__name__}"
    checks["keyword_index"] = "ok" if len(im.keyword) > 0 else "empty"
    try:
        t = time.perf_counter()
        im.encode_query("readiness probe")
        checks["encoder"] = f"ok ({(time.perf_counter() - t) * 1000:.1f} ms)"
    except Exception as exc:
        checks["encoder"] = f"error: {type(exc).__name__}"
    checks["reranker"] = "loaded" if reranker_loaded else "not loaded (reranking requests fall back to hybrid)"
    ready = all(str(v).startswith("ok") for k, v in checks.items() if k != "reranker")
    return {"ready": ready, "checks": checks}
