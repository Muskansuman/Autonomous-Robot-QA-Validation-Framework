# Architecture

## Components

| Component | Module | Responsibility |
|---|---|---|
| Source discovery | `ingestion/pipeline.py::discover` | allowed extensions under the approved source directory only |
| Parsers | `ingestion/parsers/` | PDF (PyMuPDF; font-size heading inference, monospace → code, page numbers), HTML (BeautifulSoup; boilerplate removal, meta tags), Markdown (markdown-it; front matter) |
| Normaliser | `ingestion/normalizer.py` | NFC, quote/space normalisation, PDF hyphenation repair; never touches code blocks |
| Quality validator | `ingestion/quality.py` | empty / near-empty, missing metadata, duplicate content, encoding damage |
| Chunkers | `chunking/chunker.py` | structure-aware (section, ≤1200 chars, heading-context prefix) and fixed-size with overlap |
| Encoders | `embeddings/encoder.py` | LSA (default), GloVe-SIF, Sentence Transformers (optional); all L2-normalised, fitted state frozen and versioned |
| Vector store | `indexing/vector_store.py` | Qdrant (embedded or server); payload filters; point ID = uuid5(chunk_id, document_hash) |
| Keyword index | `indexing/keyword_index.py` | BM25 over title + section path + body; immutable snapshot swapped atomically |
| Metadata store | `indexing/metadata_store.py` | SQLite: documents (with `active_hash` visibility switch), chunks, jobs, audit events |
| Index manager | `indexing/index_manager.py` | build, upsert with controlled replacement, delete, verify, GC, stats |
| Retrieval service | `retrieval/service.py` | validation → rewrite → semantic/BM25 → RRF → rerank → policy re-check → packaging; per-stage timings |
| Evaluation | `evaluation/` | metrics, runner, slices, paired bootstrap, regression gate |
| Observability | `observability/` | JSON logs with hashed queries, metrics registry with Prometheus text output, readiness |
| API | `api/` | FastAPI app factory, request/response schemas, admin auth, client scopes |

## Concurrency model

- Writes (ingest, delete, GC) are serialised by a re-entrant lock in the index manager.
- Readers use immutable snapshots: the BM25 snapshot and the chunk cache are swapped by reference.
  Visibility is decided by `active_hash`.
- Qdrant embedded mode is **not** thread-safe for concurrent reads and writes. The concurrent-update test
  caught a resized deletion mask during a search, so local-mode calls are serialised by a lock.
  Server mode is not locked.

## Swapping in neural models

- Dense retrieval: set `embedding.preferred: sentence_transformer` (with the model available locally).
  Rebuild the index, retrain the reranker and re-run the evaluation.
- Cross-encoder: implement `score(query, candidates, variants)` and assign it to `RetrievalService.reranker`.
