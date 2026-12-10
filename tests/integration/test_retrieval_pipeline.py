import pytest


@pytest.mark.parametrize("mode", ["semantic", "keyword", "hybrid"])
def test_each_mode_returns_traceable_evidence(platform, mode):
    _, svc = platform
    r = svc.retrieve("What can cause intermittent packet loss?", 5, mode=mode)
    assert len(r.results) == 5
    for e in r.results:
        assert e.chunk_id and e.document_id and e.source_uri and e.section and e.document_version
    assert r.latency_ms["total"] > 0


def test_exact_identifier_query_ranks_alarm_first(platform):
    _, svc = platform
    for mode in ("keyword", "hybrid"):
        top = svc.retrieve("NX-ALM-2041", 3, mode=mode).results[0]
        assert top.chunk_id.startswith("nx500-alarms:interface-alarms/nx-alm-2041")


def test_metadata_filters_are_enforced(platform):
    _, svc = platform
    for mode in ("semantic", "keyword", "hybrid"):
        r = svc.retrieve("interface error counters", 10, {"version": "1.2"}, mode=mode,
                         use_query_rewriting=True)
        assert r.results and all(e.document_version == "1.2" for e in r.results)
        r = svc.retrieve("trunk native vlan", 10, {"product": ["nx300"]}, mode=mode)
        assert r.results and all(e.document_id == "nx300-vlan" for e in r.results)


def test_reranking_and_rewriting_paths(platform):
    _, svc = platform
    if svc.reranker is None:
        pytest.skip("reranker model not trained yet (run scripts/run_evaluation.py)")
    r = svc.retrieve("alarm 3012 raised on edge router", 5, use_query_rewriting=True, use_reranking=True)
    assert r.reranked and len(r.query_variants) == 2
    assert "rerank" in r.latency_ms
    assert r.results[0].chunk_id.startswith("nx500-alarms:routing-alarms/nx-alm-3012")


def test_passage_text_excludes_heading_prefix(platform):
    _, svc = platform
    e = svc.retrieve("NX-ALM-1001", 1, mode="keyword").results[0]
    assert not e.text.startswith(e.title + " >")
    assert e.section == "Hardware Alarms / NX-ALM-1001 Power Supply Failure"


def test_page_numbers_for_pdf_evidence(platform):
    _, svc = platform
    e = svc.retrieve("support bundle private keys", 1, {"document_id": "nx500-tsg-v2.0"}, mode="keyword").results[0]
    assert e.page == 3 and e.source_uri.endswith(".pdf")


def test_index_stats_consistent(platform):
    im, _ = platform
    s = im.stats()
    assert s["active_documents"] == 15 and s["active_chunks"] == s["vector_points"] == s["keyword_index_size"]
    assert s["orphan_chunk_rows"] == 0 and s["vector_keyword_consistent"]
