import pytest
from fastapi.testclient import TestClient

from retrieval_platform.api.main import create_app
from retrieval_platform.api.state import AppState
from retrieval_platform.observability.metrics import Metrics


@pytest.fixture()
def client(platform, cfg, monkeypatch):
    monkeypatch.setenv("RP_API_KEY", "test-key")
    im, svc = platform
    state = AppState(im=im, svc=svc, metrics=Metrics([5, 10, 50]), settings=cfg, client_scopes=None)
    with TestClient(create_app(state)) as c:
        yield c, state


def test_health_ready_metrics(client):
    c, _ = client
    assert c.get("/health").json() == {"status": "ok"}
    assert c.get("/ready").json()["ready"] is True
    c.post("/v1/retrieve", json={"query": "NX-ALM-2041"})
    assert "retrieval_requests_total" in c.get("/metrics").text


def test_retrieve_contract(client):
    c, _ = client
    r = c.post("/v1/retrieve", json={"query": "What can cause intermittent packet loss?", "top_k": 3,
                                     "filters": {"product": "nx500", "version": "1.2"}, "use_reranking": True})
    assert r.status_code == 200
    body = r.json()
    assert len(body["results"]) == 3 and body["retrieval"]["index_version"]
    for e in body["results"]:
        assert e["document_version"] == "1.2" and e["source_uri"] and e["chunk_id"] and e["section"]
    assert body["latency_ms"]["total"] > 0


@pytest.mark.parametrize("payload", [{"query": ""}, {"query": "x", "top_k": 0}, {"query": "x", "mode": "magic"},
                                     {"query": "x", "filters": {"owner": "y"}}])
def test_retrieve_validation(client, payload):
    c, _ = client
    assert c.post("/v1/retrieve", json=payload).status_code == 422


def test_admin_endpoints_require_key(client):
    c, _ = client
    assert c.post("/v1/ingest", json={"source_path": "qos_guide.md"}).status_code == 401
    assert c.delete("/v1/documents/nx500-qos", headers={"X-API-Key": "wrong"}).status_code == 401


def test_admin_disabled_without_configured_key(client, monkeypatch):
    c, _ = client
    monkeypatch.delenv("RP_API_KEY")
    assert c.post("/v1/ingest", json={"source_path": "qos_guide.md"}).status_code == 503


def test_ingest_status_and_traversal_guard(client):
    c, _ = client
    h = {"X-API-Key": "test-key"}
    r = c.post("/v1/ingest", json={"source_path": "qos_guide.md"}, headers=h).json()
    assert r["status"] == "skipped_unchanged"
    assert c.get(f"/v1/ingest/{r['job_id']}", headers=h).json()["status"] == "skipped_unchanged"
    assert c.post("/v1/ingest", json={"source_path": "../../configs/retrieval.yaml"}, headers=h).status_code == 400
    assert c.get("/v1/ingest/job-missing", headers=h).status_code == 404
    assert c.delete("/v1/documents/does-not-exist", headers=h).status_code == 404


def test_client_scopes_enforce_document_access(client):
    c, state = client
    state.client_scopes = {"vlan-team": ["nx300"]}
    try:
        assert c.post("/v1/retrieve", json={"query": "packet loss"}).status_code == 401
        r = c.post("/v1/retrieve", json={"query": "packet loss duplex trunk", "top_k": 10},
                   headers={"X-Client-Key": "vlan-team"})
        assert r.status_code == 200 and all(e["document_id"] == "nx300-vlan" for e in r.json()["results"])
        r = c.post("/v1/retrieve", json={"query": "x", "filters": {"product": "nx500"}},
                   headers={"X-Client-Key": "vlan-team"})
        assert r.status_code == 403
    finally:
        state.client_scopes = None
