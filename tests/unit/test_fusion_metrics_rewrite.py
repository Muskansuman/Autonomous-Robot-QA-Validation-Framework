import math

import pytest

from retrieval_platform.evaluation.metrics import query_metrics
from retrieval_platform.indexing.vector_store import build_filter
from retrieval_platform.retrieval.fusion import rrf
from retrieval_platform.retrieval.query_rewriter import expand, rewrite
from retrieval_platform.retrieval.service import QueryValidationError, validate_query


# ------------------------------------------------------------------ RRF
def test_rrf_scores_match_formula():
    fused = dict((d, s) for d, s, _ in rrf({"a": ["x", "y"], "b": ["y", "z"]}, k=60))
    assert fused["y"] == pytest.approx(1 / 62 + 1 / 61)
    assert fused["x"] == pytest.approx(1 / 61)
    assert fused["z"] == pytest.approx(1 / 62)


def test_rrf_order_sources_and_duplicates():
    out = rrf({"a": ["x", "y", "x"], "b": ["y"]}, k=60)
    assert [d for d, _, _ in out] == ["y", "x"]
    assert out[0][2] == ["a", "b"]
    assert dict((d, s) for d, s, _ in out)["x"] == pytest.approx(1 / 61)  # duplicate in a list ignored


def test_rrf_tie_break_is_deterministic():
    out = rrf({"a": ["b_doc"], "b": ["a_doc"]}, k=60)
    assert [d for d, _, _ in out] == ["a_doc", "b_doc"]


# --------------------------------------------------------------- metrics
CHUNK_SECTION = {"c1": "s1", "c2": "s2", "c3": "s3", "c4": "s1"}


def test_metrics_hand_computed():
    rel = {"s2": 2, "s3": 1}
    m = query_metrics(["c1", "c2", "c4", "c3"], CHUNK_SECTION, rel, [1, 3], mrr_k=10)
    assert m["mrr@10"] == 0.5
    assert m["precision@3"] == pytest.approx(1 / 3)
    assert m["recall@3"] == 0.5 and m["hit@1"] == 0.0 and m["hit@3"] == 1.0
    dcg = 3 / math.log2(3)
    idcg = 3 / math.log2(2) + 1 / math.log2(3)
    assert m["ndcg@3"] == pytest.approx(dcg / idcg)


def test_ndcg_does_not_reward_duplicate_sections():
    rel = {"s1": 2}
    once = query_metrics(["c1", "c2"], CHUNK_SECTION, rel, [2])["ndcg@2"]
    twice = query_metrics(["c1", "c4"], CHUNK_SECTION, rel, [2])["ndcg@2"]
    assert once == twice == 1.0


def test_mrr_zero_when_nothing_relevant():
    assert query_metrics(["c1"], CHUNK_SECTION, {"s9": 2}, [1])["mrr@10"] == 0.0
    assert query_metrics([], CHUNK_SECTION, {"s9": 2}, [1])["empty_result"] == 1.0


# -------------------------------------------------------- query rewriting
def test_rewrite_keeps_original_first_and_expands():
    v = rewrite("CRC errors on fiber")
    assert v[0] == "CRC errors on fiber"
    assert "cyclic redundancy check" in v[1] and "fibre" in v[1]


def test_rewrite_alarm_number_and_split():
    assert "NX-ALM-2041" in expand("alarm 2041 raised")
    v = rewrite("what causes CRC errors and how do I fix a duplex mismatch")
    assert len(v) == 3


def test_rewrite_no_change_returns_single_variant():
    assert rewrite("show associations output") == ["show associations output"]


# --------------------------------------------------- validation / filters
def test_validate_query_rejects_bad_input():
    with pytest.raises(QueryValidationError):
        validate_query("   ", None, 5)
    with pytest.raises(QueryValidationError):
        validate_query("x" * 1001, None, 5)
    with pytest.raises(QueryValidationError):
        validate_query("ok", {"owner": "me"}, 5)
    with pytest.raises(QueryValidationError):
        validate_query("ok", {"document_hash": "abc"}, 5)  # internal field is not client-filterable
    q, f = validate_query("a\x00b", {"product": "nx500"}, 5)
    assert q == "a b" and f == {"product": "nx500"}


def test_build_filter():
    f = build_filter({"product": ["nx300", "nx500"], "version": "2.0"})
    assert len(f.must) == 2
    assert build_filter(None) is None
    with pytest.raises(ValueError):
        build_filter({"text": "x"})
