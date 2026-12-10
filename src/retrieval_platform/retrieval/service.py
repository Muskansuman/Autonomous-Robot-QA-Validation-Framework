"""Retrieval orchestration: validation -> (rewrite) -> semantic / BM25 -> RRF ->
(rerank) -> policy checks -> evidence packaging, with per-stage latency."""
from __future__ import annotations

import re
import time
import uuid
from dataclasses import dataclass, field

import numpy as np

from retrieval_platform.common.schemas import ChunkRecord, EvidenceItem
from retrieval_platform.indexing.index_manager import IndexManager
from retrieval_platform.indexing.vector_store import FILTERABLE
from retrieval_platform.retrieval.evidence import package
from retrieval_platform.retrieval.fusion import rrf
from retrieval_platform.retrieval.lexical import lexical_search
from retrieval_platform.retrieval.query_rewriter import rewrite
from retrieval_platform.retrieval.reranker import Candidate, FeatureReranker
from retrieval_platform.retrieval.semantic import semantic_search

MAX_QUERY_CHARS = 1000
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class QueryValidationError(ValueError):
    pass


def validate_query(query: str, filters: dict | None, top_k: int) -> tuple[str, dict]:
    if not isinstance(query, str):
        raise QueryValidationError("query must be a string")
    q = _CONTROL.sub(" ", query).strip()
    if not q:
        raise QueryValidationError("query is empty")
    if len(q) > MAX_QUERY_CHARS:
        raise QueryValidationError(f"query longer than {MAX_QUERY_CHARS} characters")
    if not 1 <= top_k <= 50:
        raise QueryValidationError("top_k must be between 1 and 50")
    filters = dict(filters or {})
    bad = [k for k in filters if k not in FILTERABLE or k == "document_hash"]
    if bad:
        raise QueryValidationError(f"unsupported filter fields: {bad}")
    return q, filters


@dataclass
class RetrievalResult:
    request_id: str
    query: str
    results: list[EvidenceItem]
    method: str
    reranked: bool
    query_variants: list[str]
    latency_ms: dict[str, float]
    candidate_count: int
    ranked_chunk_ids: list[str] = field(default_factory=list)  # full final ranking (for evaluation)


class RetrievalService:
    def __init__(self, im: IndexManager, settings: dict, reranker: FeatureReranker | None = None):
        self.im, self.cfg = im, settings["retrieval"]
        self.reranker = reranker
        self._vec_cache: dict[tuple[str, str], np.ndarray] = {}

    # --------------------------------------------------------------- helpers
    def chunk_vectors(self, chunks: list[ChunkRecord]) -> np.ndarray:
        missing = [c for c in chunks if (c.chunk_id, c.content_hash) not in self._vec_cache]
        if missing:
            vecs = self.im.encoder.encode([c.text for c in missing])
            for c, v in zip(missing, vecs):
                self._vec_cache[(c.chunk_id, c.content_hash)] = v
        return np.vstack([self._vec_cache[(c.chunk_id, c.content_hash)] for c in chunks]) if chunks else \
            np.zeros((0, self.im.encoder.dim), dtype=np.float32)

    def _first_stage(self, variants: list[str], mode: str, filters: dict, timings: dict
                     ) -> tuple[list[tuple[str, float, list[str]]], dict, dict, np.ndarray | None]:
        n = self.cfg["candidates_per_retriever"]
        lists: dict[str, list[str]] = {}
        bm25_orig: dict[str, tuple[float, int]] = {}
        dense_orig: dict[str, tuple[float, int]] = {}
        qvec0 = None
        for vi, v in enumerate(variants):
            if mode in ("semantic", "hybrid"):
                t = time.perf_counter()
                qvec = self.im.encode_query(v)
                timings["embedding"] = timings.get("embedding", 0) + (time.perf_counter() - t) * 1000
                t = time.perf_counter()
                hits = semantic_search(self.im, qvec, n, filters)
                timings["vector_search"] = timings.get("vector_search", 0) + (time.perf_counter() - t) * 1000
                lists[f"semantic:{vi}"] = [cid for cid, _ in hits]
                if vi == 0:
                    qvec0 = qvec
                    dense_orig = {cid: (s, r) for r, (cid, s) in enumerate(hits)}
            if mode in ("keyword", "hybrid"):
                t = time.perf_counter()
                hits = lexical_search(self.im, v, n, filters)
                timings["keyword_search"] = timings.get("keyword_search", 0) + (time.perf_counter() - t) * 1000
                lists[f"bm25:{vi}"] = [cid for cid, _ in hits]
                if vi == 0:
                    bm25_orig = {cid: (s, r) for r, (cid, s) in enumerate(hits)}
        t = time.perf_counter()
        if len(lists) == 1:
            (name, ids), = lists.items()
            fused = [(cid, 1.0 / (self.cfg["fusion"]["rrf_k"] + r), [name]) for r, cid in enumerate(ids, 1)]
        else:
            fused = rrf(lists, k=self.cfg["fusion"]["rrf_k"])
        timings["fusion"] = (time.perf_counter() - t) * 1000
        return fused, bm25_orig, dense_orig, qvec0

    def build_candidates(self, query: str, fused, bm25_orig, dense_orig, qvec, limit: int) -> list[Candidate]:
        cands = []
        top = [(cid, s) for cid, s, _ in fused[:limit] if self.im.get_chunk(cid) is not None]
        chunks = [self.im.get_chunk(cid) for cid, _ in top]
        if qvec is None:
            qvec = self.im.encode_query(query)
        sims = self.chunk_vectors(chunks) @ qvec if chunks else []
        for (cid, s), chunk, sim in zip(top, chunks, sims):
            bm, rb = bm25_orig.get(cid, (0.0, None))
            _, rd = dense_orig.get(cid, (0.0, None))
            cands.append(Candidate(chunk=chunk, rrf=s, bm25=bm, dense=float(sim), rank_bm25=rb, rank_dense=rd))
        return cands

    # ------------------------------------------------------------------ main
    def retrieve(self, query: str, top_k: int | None = None, filters: dict | None = None, mode: str = "hybrid",
                 use_query_rewriting: bool = False, use_reranking: bool = False) -> RetrievalResult:
        timings: dict[str, float] = {}
        t_all = time.perf_counter()
        top_k = top_k or self.cfg["default_top_k"]
        t = time.perf_counter()
        query, filters = validate_query(query, filters, top_k)
        timings["validation"] = (time.perf_counter() - t) * 1000
        if mode not in ("semantic", "keyword", "hybrid"):
            raise QueryValidationError(f"unknown retrieval mode {mode}")

        t = time.perf_counter()
        variants = rewrite(query, self.cfg["query_rewriting"]["max_variants"]) if use_query_rewriting else [query]
        timings["rewrite"] = (time.perf_counter() - t) * 1000

        fused, bm25_orig, dense_orig, qvec = self._first_stage(variants, mode, filters, timings)
        reranked = False
        if use_reranking and self.reranker is not None and fused:
            t = time.perf_counter()
            cands = self.build_candidates(query, fused, bm25_orig, dense_orig, qvec, self.cfg["rerank_candidates"])
            src = {cid: srcs for cid, _, srcs in fused}
            ranked = [(c.chunk, s, src.get(c.chunk.chunk_id, [])) for c, s in self.reranker.rerank(query, cands, variants[1:])]
            # keep first-stage tail after the reranked head
            head = {ch.chunk_id for ch, _, _ in ranked}
            tail_floor = min((s for _, s, _ in ranked), default=0.0) - 1.0
            ranked += [(self.im.get_chunk(cid), tail_floor - i * 1e-6, srcs)
                       for i, (cid, _, srcs) in enumerate(fused) if cid not in head and self.im.get_chunk(cid)]
            timings["rerank"] = (time.perf_counter() - t) * 1000
            reranked = True
        else:
            ranked = [(self.im.get_chunk(cid), s, srcs) for cid, s, srcs in fused if self.im.get_chunk(cid)]

        # Policy check: enforce filters again on the final list (defence in depth -
        # rewritten variants or a misbehaving retriever must not widen the scope).
        t = time.perf_counter()
        doc_types = None
        if "document_type" in filters:
            doc_types = {d["document_id"]: d["document_type"] for d in self.im.meta.list_documents("active")}

        def allowed(c: ChunkRecord) -> bool:
            for k, v in filters.items():
                vals = v if isinstance(v, (list, tuple)) else [v]
                actual = doc_types.get(c.document_id) if k == "document_type" else getattr(c, k)
                if actual not in vals:
                    return False
            return True
        ranked = [r for r in ranked if allowed(r[0])]
        evidence, _dropped = package(ranked, top_k)
        timings["policy_and_packaging"] = (time.perf_counter() - t) * 1000
        timings["total"] = (time.perf_counter() - t_all) * 1000
        method = mode + ("+rewrite" if use_query_rewriting else "") + ("+rerank" if reranked else "")
        return RetrievalResult(
            request_id="req-" + uuid.uuid4().hex[:12], query=query, results=evidence, method=method,
            reranked=reranked, query_variants=variants,
            latency_ms={k: round(v, 3) for k, v in timings.items()}, candidate_count=len(fused),
            ranked_chunk_ids=[r[0].chunk_id for r in ranked])
