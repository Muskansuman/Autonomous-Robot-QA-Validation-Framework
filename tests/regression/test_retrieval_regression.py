"""Retrieval quality gate: re-runs the golden set on the held-out TEST split and
fails if a metric drops more than the configured threshold below the approved
baseline (artifacts/evaluation/baseline_metrics.json)."""
import json

import pytest

from retrieval_platform.common.config import PROJECT_ROOT
from retrieval_platform.evaluation import regression
from retrieval_platform.evaluation.dataset import load_golden
from retrieval_platform.evaluation.runner import CONFIGS, Platform, run_config, summarize

GATED = ["keyword_bm25", "hybrid_rrf", "hybrid+rerank"]


def test_no_retrieval_regression(platform, cfg):
    base_path = PROJECT_ROOT / cfg["evaluation"]["regression"]["baseline"]
    if not base_path.exists():
        pytest.skip("no approved baseline yet")
    baseline = json.loads(base_path.read_text())["metrics"]
    im, svc = platform
    if svc.reranker is None:
        pytest.skip("reranker not trained")
    p = Platform(im, svc, {c.chunk_id: f"{c.document_id}#{c.section_id}" for c in im.active_chunks()})
    queries = load_golden(PROJECT_ROOT / cfg["evaluation"]["dataset"])
    current = {}
    for name in GATED:
        rows = run_config(p, queries, CONFIGS[name], cfg["evaluation"]["k_values"], warmup=False)
        s = summarize(rows, "test")
        current[name] = {m: s[m] for m in ("recall@5", "mrr@10", "ndcg@5")}
    max_drop = {"recall@5": cfg["evaluation"]["regression"]["max_drop"]["recall@5"],
                "mrr@10": cfg["evaluation"]["regression"]["max_drop"]["mrr"],
                "ndcg@5": cfg["evaluation"]["regression"]["max_drop"]["ndcg@5"]}
    result = regression.compare(current, {k: baseline[k] for k in GATED}, max_drop)
    assert result["passed"], result["failures"]


def test_golden_set_labels_resolve_to_indexed_sections(platform, cfg):
    im, _ = platform
    sections = {f"{c.document_id}#{c.section_id}" for c in im.active_chunks()}
    for q in load_golden(PROJECT_ROOT / cfg["evaluation"]["dataset"]):
        assert set(q.relevant_sections) <= sections, q.query_id
