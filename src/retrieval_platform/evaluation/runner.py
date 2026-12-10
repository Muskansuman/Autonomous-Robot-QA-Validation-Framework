"""Evaluation runner: builds an index for a (encoder, chunker) setup, optionally
trains the reranker on the dev split, runs retrieval configurations over the
golden set and aggregates metrics, slices, latency and paired bootstrap CIs."""
from __future__ import annotations

import copy
import random
import statistics
from dataclasses import dataclass
from pathlib import Path

from retrieval_platform.common.schemas import GoldenQuery
from retrieval_platform.embeddings.encoder import build_encoder
from retrieval_platform.evaluation.dataset import slice_values
from retrieval_platform.evaluation.metrics import mean_metrics, query_metrics
from retrieval_platform.indexing.index_manager import IndexManager
from retrieval_platform.retrieval.reranker import FeatureReranker
from retrieval_platform.retrieval.service import RetrievalService

CONFIGS = {
    "semantic": dict(mode="semantic", use_query_rewriting=False, use_reranking=False),
    "keyword_bm25": dict(mode="keyword", use_query_rewriting=False, use_reranking=False),
    "hybrid_rrf": dict(mode="hybrid", use_query_rewriting=False, use_reranking=False),
    "hybrid+rewrite": dict(mode="hybrid", use_query_rewriting=True, use_reranking=False),
    "hybrid+rerank": dict(mode="hybrid", use_query_rewriting=False, use_reranking=True),
    "hybrid+rewrite+rerank": dict(mode="hybrid", use_query_rewriting=True, use_reranking=True),
}
EVAL_DEPTH = 10


@dataclass
class Platform:
    im: IndexManager
    svc: RetrievalService
    chunk_section: dict[str, str]


def build_platform(settings: dict, root: Path, encoder_name: str, chunking_strategy: str = "structure",
                   chunking_overrides: dict | None = None) -> Platform:
    s = copy.deepcopy(settings)
    if chunking_overrides:
        s["chunking"][chunking_strategy].update(chunking_overrides)
    im = IndexManager(encoder=build_encoder(s["retrieval"]["embedding"], encoder_name), settings=s, root=root,
                      chunking_strategy=chunking_strategy)
    results = im.build_from_directory(root / s["ingestion"]["source_dir"])
    bad = [r for r in results if r["status"] != "succeeded"]
    if bad:
        raise RuntimeError(f"index build failed: {bad}")
    svc = RetrievalService(im, s)
    chunk_section = {c.chunk_id: f"{c.document_id}#{c.section_id}" for c in im.active_chunks()}
    return Platform(im, svc, chunk_section)


def train_reranker(p: Platform, queries: list[GoldenQuery], meta: dict | None = None) -> FeatureReranker:
    """Train on dev-split queries only, using hybrid first-stage candidates."""
    examples = []
    cfg = p.svc.cfg
    for q in queries:
        if q.split != "dev":
            continue
        timings: dict = {}
        fused, bm25, dense, qvec = p.svc._first_stage([q.query], "hybrid", q.filters, timings)
        cands = p.svc.build_candidates(q.query, fused, bm25, dense, qvec, cfg["rerank_candidates"])
        labels = [int(q.relevant_sections.get(p.chunk_section[c.chunk.chunk_id], 0) > 0) for c in cands]
        examples.append((q.query, cands, labels))
    return FeatureReranker.train(examples, meta={**(meta or {}), "train_split": "dev",
                                                 "train_queries": len(examples)})


def run_config(p: Platform, queries: list[GoldenQuery], config: dict, k_values: list[int], warmup: bool = True
               ) -> list[dict]:
    if warmup:
        for q in queries[:10]:
            p.svc.retrieve(q.query, EVAL_DEPTH, q.filters, **config)
    rows = []
    for q in queries:
        r = p.svc.retrieve(q.query, EVAL_DEPTH, q.filters, **config)
        ranking = r.ranked_chunk_ids[:EVAL_DEPTH]
        m = query_metrics(ranking, p.chunk_section, q.relevant_sections, k_values, mrr_k=EVAL_DEPTH)
        rows.append({"query_id": q.query_id, "split": q.split, "query": q.query, **slice_values(q),
                     "metrics": m, "latency_ms": r.latency_ms, "variants": r.query_variants,
                     "top5": [{"chunk_id": c, "section": p.chunk_section[c],
                               "grade": q.relevant_sections.get(p.chunk_section[c], 0)} for c in ranking[:5]]})
    return rows


def summarize(rows: list[dict], split: str | None = None, query_set: str | None = None) -> dict:
    sel = [r for r in rows if (split is None or r["split"] == split)
           and (query_set is None or r["query_set"] == query_set)]
    lat = [r["latency_ms"]["total"] for r in sel]
    out = {"n_queries": len(sel), **{k: round(v, 4) for k, v in mean_metrics([r["metrics"] for r in sel]).items()}}
    if lat:
        lat_sorted = sorted(lat)
        out["latency_ms_mean"] = round(statistics.mean(lat), 3)
        out["latency_ms_p50"] = round(statistics.median(lat), 3)
        out["latency_ms_p95"] = round(lat_sorted[min(len(lat) - 1, int(0.95 * len(lat)))], 3)
        stages = {}
        for r in sel:
            for k, v in r["latency_ms"].items():
                stages.setdefault(k, []).append(v)
        out["stage_latency_ms_mean"] = {k: round(statistics.mean(v), 3) for k, v in stages.items()}
    return out


def slices(rows: list[dict], split: str, metrics: tuple[str, ...]) -> dict:
    out: dict = {}
    sel = [r for r in rows if r["split"] == split]
    for dim in ("query_set", "category", "query_form", "difficulty", "has_acronym", "metadata_filter", "product", "multi_part"):
        groups: dict[str, list[dict]] = {}
        for r in sel:
            groups.setdefault(r[dim], []).append(r)
        out[dim] = {g: {"n": len(rs), **{m: round(statistics.mean(x["metrics"][m] for x in rs), 4) for m in metrics}}
                    for g, rs in sorted(groups.items())}
    return out


def paired_bootstrap(a: list[dict], b: list[dict], metric: str, split: str, n: int = 5000, seed: int = 7) -> dict:
    """95% CI for mean(b - a) over the same queries (b = candidate, a = reference)."""
    ma = {r["query_id"]: r["metrics"][metric] for r in a if r["split"] == split}
    mb = {r["query_id"]: r["metrics"][metric] for r in b if r["split"] == split}
    ids = sorted(ma)
    diffs = [mb[i] - ma[i] for i in ids]
    rng = random.Random(seed)
    boots = sorted(statistics.mean(rng.choice(diffs) for _ in diffs) for _ in range(n))
    return {"metric": metric, "mean_diff": round(statistics.mean(diffs), 4),
            "ci95": [round(boots[int(0.025 * n)], 4), round(boots[int(0.975 * n)], 4)],
            "wins": sum(d > 0 for d in diffs), "losses": sum(d < 0 for d in diffs), "ties": sum(d == 0 for d in diffs)}
