"""FastAPI service.

Public:   GET /health, GET /ready, GET /metrics, POST /v1/retrieve, GET /v1/index/stats
Admin:    POST /v1/ingest, GET /v1/ingest/{job_id}, POST /v1/documents/{id}/reindex,
          DELETE /v1/documents/{id}, POST /v1/evaluate
Admin endpoints require the X-API-Key header to match RP_API_KEY and are
disabled (503) when RP_API_KEY is not set.

Document-level access control: when RP_CLIENT_SCOPES is set, a retrieval client
must send X-Client-Key; results are restricted server-side to the products that
key may read, independent of the query and of any client-supplied filter.

Run: uvicorn retrieval_platform.api.main:app
"""
from __future__ import annotations

import hmac
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import PlainTextResponse

from retrieval_platform.api.schemas.models import (EvaluateRequest, IngestRequest, RetrievalInfo, RetrieveRequest,
                                                   RetrieveResponse)
from retrieval_platform.api.state import AppState, build_state
from retrieval_platform.common.config import PROJECT_ROOT
from retrieval_platform.observability.health import readiness
from retrieval_platform.observability.logging import redact_query
from retrieval_platform.retrieval.service import QueryValidationError


def create_app(state: AppState | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "rp", None) is None:
            app.state.rp = build_state()
        yield

    app = FastAPI(title="Technical Knowledge Retrieval API", version="1.0.0", lifespan=lifespan)
    app.state.rp = state

    def st(request: Request) -> AppState:
        return request.app.state.rp

    def require_admin(x_api_key: str | None = Header(default=None)) -> None:
        expected = os.environ.get("RP_API_KEY")
        if not expected:
            raise HTTPException(503, "admin endpoints are disabled: set RP_API_KEY to enable them")
        if not x_api_key or not hmac.compare_digest(x_api_key, expected):
            raise HTTPException(401, "invalid or missing X-API-Key")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready(request: Request):
        s = st(request)
        r = readiness(s.im, s.svc.reranker is not None)
        if not r["ready"]:
            raise HTTPException(503, r)
        return r

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics(request: Request):
        return st(request).metrics.prometheus()

    @app.post("/v1/retrieve", response_model=RetrieveResponse)
    def retrieve(body: RetrieveRequest, request: Request, x_client_key: str | None = Header(default=None)):
        s = st(request)
        filters = dict(body.filters)
        if s.client_scopes is not None:
            allowed = s.client_scopes.get(x_client_key or "")
            if allowed is None:
                raise HTTPException(401, "unknown or missing X-Client-Key")
            requested = filters.get("product")
            req_list = [requested] if isinstance(requested, str) else (requested or allowed)
            scope = [p for p in req_list if p in allowed]
            if not scope:
                raise HTTPException(403, "requested product is outside this client's scope")
            filters["product"] = scope
        t = time.perf_counter()
        try:
            r = s.svc.retrieve(body.query, body.top_k, filters, body.mode, body.use_query_rewriting,
                               body.use_reranking)
        except QueryValidationError as exc:
            s.metrics.inc("retrieval_requests_total", outcome="invalid")
            raise HTTPException(422, str(exc)) from exc
        except Exception:
            s.metrics.inc("retrieval_requests_total", outcome="error")
            s.logger.exception("retrieval failed", extra={"fields": redact_query(
                body.query, s.settings["observability"]["log_raw_queries"])})
            raise HTTPException(500, "retrieval failed")
        s.metrics.inc("retrieval_requests_total", outcome="ok", method=r.method)
        if not r.results:
            s.metrics.inc("retrieval_empty_results_total")
        for stage, ms in r.latency_ms.items():
            s.metrics.observe_ms("retrieval_stage_latency_ms", ms, stage=stage)
        s.logger.info("retrieve", extra={"fields": {
            "request_id": r.request_id, "method": r.method, "results": len(r.results),
            "candidates": r.candidate_count, "latency_ms": r.latency_ms["total"],
            **redact_query(body.query, s.settings["observability"]["log_raw_queries"])}})
        return RetrieveResponse(
            request_id=r.request_id, query=r.query, results=r.results,
            retrieval=RetrievalInfo(method=r.method, reranked=r.reranked, query_variants=r.query_variants,
                                    candidate_count=r.candidate_count, index_version=s.im.index_version,
                                    encoder=s.im.encoder.model_id),
            latency_ms={**r.latency_ms, "http_handler_total": round((time.perf_counter() - t) * 1000, 3)})

    @app.get("/v1/index/stats")
    def index_stats(request: Request):
        return st(request).im.stats()

    # ------------------------------------------------------------- admin
    def resolve_source(s: AppState, source_path: str) -> Path:
        base = (PROJECT_ROOT / s.settings["ingestion"]["source_dir"]).resolve()
        p = (base / source_path).resolve()
        if base not in p.parents and p != base:
            raise HTTPException(400, "source_path must be inside the approved source directory")
        if not p.is_file():
            raise HTTPException(404, "source file not found")
        return p

    @app.post("/v1/ingest", dependencies=[Depends(require_admin)])
    def ingest(body: IngestRequest, request: Request):
        s = st(request)
        result = s.im.ingest_file(resolve_source(s, body.source_path))
        s.metrics.inc("ingestion_jobs_total", status=result["status"])
        return result

    @app.get("/v1/ingest/{job_id}", dependencies=[Depends(require_admin)])
    def ingest_status(job_id: str, request: Request):
        job = st(request).im.meta.get_job(job_id)
        if job is None:
            raise HTTPException(404, "job not found")
        return job

    @app.post("/v1/documents/{document_id}/reindex", dependencies=[Depends(require_admin)])
    def reindex(document_id: str, request: Request):
        r = st(request).im.reindex_document(document_id)
        if r.get("status") == "not_found":
            raise HTTPException(404, "document not found")
        return r

    @app.delete("/v1/documents/{document_id}", dependencies=[Depends(require_admin)])
    def delete(document_id: str, request: Request):
        r = st(request).im.delete_document(document_id)
        if r.get("status") == "not_found":
            raise HTTPException(404, "document not found")
        st(request).metrics.inc("deletions_total", status=r["status"])
        return r

    @app.post("/v1/evaluate", dependencies=[Depends(require_admin)])
    def evaluate(body: EvaluateRequest, request: Request):
        from retrieval_platform.evaluation.dataset import load_golden
        from retrieval_platform.evaluation.runner import CONFIGS, Platform, run_config, summarize
        s = st(request)
        unknown = [c for c in body.configs if c not in CONFIGS]
        if unknown:
            raise HTTPException(422, f"unknown configs: {unknown}")
        queries = load_golden(PROJECT_ROOT / s.settings["evaluation"]["dataset"])
        p = Platform(s.im, s.svc, {c.chunk_id: f"{c.document_id}#{c.section_id}" for c in s.im.active_chunks()})
        out = {}
        for c in body.configs:
            rows = run_config(p, queries, CONFIGS[c], s.settings["evaluation"]["k_values"], warmup=False)
            out[c] = summarize(rows, None if body.split == "all" else body.split)
        return {"split": body.split, "index_version": s.im.index_version, "results": out,
                "note": "index state may differ from the evaluation baseline after updates or deletions"}

    return app


app = create_app()
