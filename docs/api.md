# API

Interactive docs: `GET /docs` (OpenAPI) when the service is running.

## POST /v1/retrieve
Request: `query` (1–1000 chars), `top_k` (1–50, default 5), `filters` (product, version, document_type,
document_id; string or list), `mode` (semantic | keyword | hybrid), `use_query_rewriting`, `use_reranking`.

Errors: 422 for validation (empty query, bad top_k, unknown mode, unsupported filter field);
401/403 when client scopes are configured and the key is missing, unknown or out of scope.

Response: `request_id`, `query`, `results[]` (EvidenceItem), `retrieval` (method, reranked,
query_variants, candidate_count, index_version, encoder), `latency_ms` per stage.

## Admin (header `X-API-Key`, enabled only when `RP_API_KEY` is set)
- `POST /v1/ingest {"source_path": "qos_guide.md"}` returns the job result
  (`succeeded` | `skipped_unchanged` | `rejected` | `failed`).
- `GET /v1/ingest/{job_id}` returns the job record with verification details.
- `POST /v1/documents/{id}/reindex` and `DELETE /v1/documents/{id}`.
- `POST /v1/evaluate {"configs": ["hybrid_rrf", "hybrid+rerank"], "split": "test"}`.

## Access control
`RP_CLIENT_SCOPES='{"client-a": ["nx500"]}'` makes `X-Client-Key` mandatory for retrieval. The server
intersects the requested product filter with the key's scope, then re-checks every returned passage.
