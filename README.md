# Technical Knowledge Retrieval & Evaluation Platform

### RAG retrieval · Hybrid search · Reranking · FastAPI · Retrieval evaluation · Index operations

> **Project status: implemented (v1.0).** Every component in the original plan is built, tested and
> evaluated. All metrics in this README were **measured** by the scripts in this repository on
> 2026-12-10 (2 CPU cores, Python 3.13). The corpus is small and synthetic, so read
> [Limitations](#11-limitations) before quoting any number. [Deviations from the plan](#10-deviations-from-the-original-plan) are listed explicitly.

## 1. What it does

A retrieval service that ingests technical documentation (PDF, HTML, Markdown) and returns ranked,
**traceable evidence passages** for network-troubleshooting queries. Every passage carries document ID,
title, section path, page (PDF), source URI, version and update date.

```
 PDF / HTML / Markdown ──► parse ──► normalise ──► quality checks ──► structure-aware chunking + metadata
                                                                              │
                                          ┌───────────────────────────────────┴──────────────┐
                                          ▼                                                  ▼
                              embeddings (LSA, pinned)                           BM25 (identifier-aware tokens)
                              Qdrant vector store                                 rank-bm25, atomic snapshot swap
                                          │                                                  │
 query ─► validation ─► (rule-based rewrite) ─► semantic search ───────► RRF (k=60) ◄──── keyword search
                                                                              │
                                              (logistic-regression feature reranker, top 30)
                                                                              │
                                          policy/filter re-check ─► evidence packaging ─► FastAPI
 Golden set (154 queries) ─► evaluation runner ─► metrics, slices, bootstrap CIs ─► regression gate ─► report
 Document events ─► hash compare ─► stage ─► atomic activate ─► GC old chunks ─► verify ─► audit log
```

## 2. Headline results (held-out test split, n = 74)

| Configuration | Recall@5 | Precision@5* | MRR@10 | nDCG@5 | p50 latency |
|---|---|---|---|---|---|
| Semantic only (LSA) | 0.844 | 0.251 | 0.860 | 0.835 | 3.4 ms |
| Keyword only (BM25) | **0.873** | 0.257 | 0.865 | **0.848** | **0.25 ms** |
| Hybrid (RRF) | 0.830 | 0.246 | 0.857 | 0.828 | 4.1 ms |
| Hybrid + query rewriting | 0.857 | 0.254 | 0.850 | 0.836 | 4.0 ms |
| Hybrid + reranking | 0.868 | 0.257 | **0.866** | 0.847 | 5.3 ms |
| Hybrid + rewriting + reranking | 0.868 | 0.257 | **0.866** | 0.847 | 5.6 ms |

\*Precision@5 can reach at most about 0.32 here, because test queries have 1.58 relevant sections on average.

**What the measurements show:**

1. **Hybrid search was not better here.** RRF fusion did not beat BM25 alone (nDCG@5 −0.020, 95% CI
   [−0.045, +0.002]), and it lowered Recall@5 (−0.043, CI [−0.090, −0.005]). The plan said not to assume
   hybrid helps without measuring it, and on this corpus it didn't.
2. **The reranker fixes what fusion costs.** Reranking improves hybrid by nDCG@5 +0.020 (CI [+0.004, +0.040],
   9 wins / 1 loss) and Recall@5 +0.038 (CI [+0.005, +0.081]). The result only matches BM25 alone
   (difference −0.0005), and on the dev split the reranker showed no gain at all.
3. **Vocabulary-mismatch queries are the real problem.** On the 21 held-out *paraphrase* queries, the best
   nDCG@5 is 0.61 (BM25), against ~0.95 on queries that reuse the documentation's wording. BM25 with query
   rewriting reaches 0.63 on that subset.
4. **Chunking matters more than any retrieval change.** Structure-aware chunks with a heading-context prefix
   score nDCG@5 0.828 (hybrid). Dropping the heading prefix gives 0.767. Fixed 500-character windows give
   0.629, and fixed 800-character windows give 0.521. The labelling setup partly favours structure-aware
   chunks (see the report).
5. **General-domain embeddings struggle with this vocabulary.** Pretrained GloVe-SIF scored nDCG@5 0.552
   on dev, against 0.831 for the corpus-fitted LSA, so LSA was selected on the dev split.
6. **The RRF k value had no effect.** Changing k from 1 to 300 changes no metric: it reorders some results,
   but only below the relevant ones.
7. **All 18 index-lifecycle cases pass.** The suite covers updates, deletions, out-of-order versions,
   injected failures at every write stage, retry, garbage-collection failure, and concurrent reads during
   updates. The concurrency test found a real bug: Qdrant's embedded local mode is not safe for concurrent
   reads and writes. It is now fixed.

Full report with slices, bootstrap tables, per-stage latency and reranker weights:
[`artifacts/reports/evaluation_report.md`](artifacts/reports/evaluation_report.md) (also `.html`).
Lifecycle report: [`artifacts/reports/index_lifecycle_report.md`](artifacts/reports/index_lifecycle_report.md).

## 3. Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/download_models.py        # GloVe vectors (checksum-pinned), used by the glove_sif encoder and the eval
python scripts/build_sample_corpus.py    # renders data/corpus_src -> data/sample_docs (PDF/HTML/MD)
python scripts/build_golden_set.py       # validates labels, writes golden_queries_v2.jsonl
pytest -q                                # 60 tests: unit, ingestion, integration, API, lifecycle, regression gate
python scripts/run_evaluation.py         # all experiments + regression check -> artifacts/evaluation/
python scripts/lifecycle_demo.py         # 18 operational cases -> artifacts/reports/
python scripts/make_report.py            # evaluation_report.md / .html

cp .env.example .env                     # set RP_API_KEY to enable admin endpoints
export RP_API_KEY=change-me
PYTHONPATH=src uvicorn retrieval_platform.api.main:app --port 8000
```

```bash
curl -s localhost:8000/v1/retrieve -H 'content-type: application/json' -d '{
  "query": "What can cause intermittent packet loss?", "top_k": 3,
  "filters": {"product": "nx500", "version": "2.0"}, "use_reranking": true}'
```

Example response (abridged from a real call; the `latency_ms` values shown are the test-split stage means for `hybrid+rerank`, not this single call's timings):

```json
{
  "request_id": "req-d4ca1dfa831a",
  "results": [{
      "rank": 1,
      "chunk_id": "nx500-tsg-v2.0:packet-loss/intermittent-packet-loss:chunk-001",
      "document_id": "nx500-tsg-v2.0",
      "title": "NX-500 Edge Router Troubleshooting Guide",
      "section": "Packet Loss / Intermittent Packet Loss",
      "page": 1,
      "text": "Intermittent packet loss is most often caused by interface errors, congestion, or a duplex mismatch. ...",
      "source_uri": "data/sample_docs/nx500_troubleshooting_guide_v2.0.pdf",
      "document_version": "2.0", "updated_at": "2026-03-15",
      "retrieval_sources": ["bm25:0", "semantic:0"]
  }],
  "retrieval": {"method": "hybrid+rerank", "reranked": true, "index_version": "7ee54a92daa8",
                "encoder": "lsa-v1:d136:14243db7"},
  "latency_ms": {"embedding": 1.4, "vector_search": 1.9, "keyword_search": 0.3, "fusion": 0.07,
                 "rerank": 1.4, "total": 5.3}
}
```

## 4. Repository layout

```
configs/                 ingestion, chunking, retrieval, evaluation, observability (YAML)
data/corpus_src/         authored source documents (CC0) with front-matter metadata
data/sample_docs/        rendered corpus: 4 PDF, 4 HTML, 7 Markdown (15 documents)
data/golden_queries/     authored YAML + validated JSONL (154 queries, graded section labels, dev/test split)
src/retrieval_platform/
  ingestion/             parsers (PyMuPDF, BeautifulSoup, markdown-it), normaliser, quality checks, pipeline
  chunking/              structure-aware and fixed-size chunkers, metadata/provenance
  embeddings/            LSA, GloVe-SIF and (optional) Sentence Transformers encoders behind one interface
  indexing/              Qdrant vector store, BM25 index, SQLite metadata store, index manager (lifecycle)
  retrieval/             semantic, lexical, RRF fusion, query rewriter, reranker, evidence packaging, service
  evaluation/            dataset, metrics, runner (bootstrap, slices), regression comparison
  observability/         JSON logging with query hashing, metrics registry (Prometheus text), readiness
  api/                   FastAPI app, schemas, state
scripts/                 corpus/golden-set builders, model download, index build/ingest/inspect,
                         run_evaluation, lifecycle_demo, make_report
tests/                   unit/, ingestion/, integration/ (pipeline, lifecycle, API), regression/
artifacts/               reranker model, baseline + latest metrics, reports
docs/                    architecture, data contracts, evaluation methodology, index operations, API
.github/workflows/ci.yml tests → evaluation with regression gate → lifecycle → report artifacts
```

## 5. Data contracts and provenance

Documents and chunks follow the schemas in `src/retrieval_platform/common/schemas.py` (documented in
[`docs/data_contracts.md`](docs/data_contracts.md)). Chunk IDs are stable and readable:
`<document_id>:<section-path-slug>:chunk-NNN`. Provenance lives in the SQLite metadata store and in the
vector payload, so vector-store internal IDs are never the only record. Every chunk records the
document content hash, its own content hash and the chunker version.

## 6. Retrieval design

| Stage | Implementation | Notes |
|---|---|---|
| Tokenisation | identifier-aware: `NX-ALM-2041`, `ge-0/0/1`, `%OSPF-4-MTU_MISMATCH` kept whole **and** split | exact and partial identifier matches both work |
| Semantic | LSA (TF-IDF 1–2 grams → 136-d SVD), Qdrant cosine | selected on dev split over GloVe-SIF; frozen after fitting |
| Keyword | BM25 (k1 = 1.2, b = 0.75) over title + section path + body | rebuilt and swapped atomically on change |
| Fusion | RRF, k = 60, deterministic tie-break | candidates: 50 per retriever |
| Rewriting | glossary (acronym ↔ expansion), user → documentation vocabulary, alarm-number normalisation, multi-part split | original query is always kept; filters are never rewritten |
| Reranking | logistic regression over 12 features (coverage, heading match, identifier match, dense similarity, ranks) | trained on dev split only; cross-encoder plugs into the same interface |
| Policy | filters re-applied to the final list; optional per-client product scopes | similarity is never treated as authorisation |

## 7. Index lifecycle

Updates use **controlled replacement**. New chunks are written under the new document hash, where they
stay invisible. The `active_hash` is then flipped in one SQLite transaction, and the old chunks are
garbage-collected afterwards. Readers only see chunks whose hash matches the active one, so a failed
update never exposes a mix of old and new chunks. Unchanged documents are skipped by content hash.
Versions older than the indexed one are rejected. Deletion removes vectors, BM25 entries and chunk rows,
verifies with probe queries that nothing is retrievable, and keeps only a tombstone (ID and status).
Details: [`docs/index_operations.md`](docs/index_operations.md).

## 8. API

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | – | liveness |
| GET | `/ready` | – | vector store, keyword index, encoder, reranker checks |
| GET | `/metrics` | – | Prometheus text: request counts, per-stage latency histograms |
| POST | `/v1/retrieve` | client key if `RP_CLIENT_SCOPES` set | retrieve and package evidence |
| GET | `/v1/index/stats` | – | counts, orphans, duplicates, freshness, job summary |
| POST | `/v1/ingest` | admin | ingest/update a file inside the approved source directory |
| GET | `/v1/ingest/{job_id}` | admin | job status and verification details |
| POST | `/v1/documents/{id}/reindex` | admin | reprocess a document |
| DELETE | `/v1/documents/{id}` | admin | remove and verify non-retrievability |
| POST | `/v1/evaluate` | admin | run golden-set evaluation against the live index |

Admin endpoints are **disabled unless `RP_API_KEY` is set**. Path traversal outside the source directory
is rejected. Raw queries are not logged: logs carry a salted hash and the query length.

## 9. Definition of done

- [x] A documented sample corpus can be ingested (15 docs, 3 formats, `data/README.md`)
- [x] Every indexed chunk has source provenance (enforced by test)
- [x] Semantic and keyword retrieval both work
- [x] Hybrid fusion is implemented and evaluated (and found not to help on its own)
- [x] Metadata filters are applied consistently (vector, BM25 and final policy check; tested in all modes)
- [x] Reranking is compared against a baseline (paired bootstrap CIs)
- [x] A versioned golden query dataset exists (v2, sha256-fingerprinted, dev/test split)
- [x] Retrieval metrics are generated reproducibly (deterministic build; config fingerprint recorded)
- [x] Document updates and deletions are supported and verified (18/18 lifecycle cases)
- [x] FastAPI exposes retrieval and health information
- [x] Logs and metrics show latency, errors and index freshness
- [x] Tests and CI produce reviewable artifacts (JUnit XML, metrics JSON, reports)
- [x] Documentation states limitations and actual measured results

## 10. Deviations from the original plan

| Plan | What was built | Why |
|---|---|---|
| Sentence Transformers embeddings | LSA (selected) and GloVe-SIF; a Sentence Transformers encoder class is included but **was not evaluated** | the model hub was unreachable from the build environment. GloVe vectors came from a GitHub release, pinned by checksum |
| Cross-encoder reranker | feature-based logistic-regression reranker | same reason; the `score(query, candidates)` interface accepts a cross-encoder |
| Chroma or Qdrant | Qdrant (embedded local mode; server URL supported) | — |
| Streamlit/Grafana dashboard | generated HTML/Markdown report + Prometheus `/metrics` | fewer moving parts for a reproducible demo |
| ClearML/MLflow (optional) | not used; every run records dataset hash, config fingerprint, encoder ID, index version | optional in the plan |
| Golden set before optimisation | v1 (110 queries) written first; 44 paraphrase queries added after v1 saturated | disclosed; reported as a separate slice |

## 11. Limitations

- **Synthetic, small corpus.** 15 documents and 137 chunks about a fictional product, written for this
  project. Absolute scores will not transfer to real documentation.
- **One author, no second reviewer.** The same person wrote the documents, the queries and the relevance
  labels. The direct query set reuses documentation wording and saturates.
- **Small test slices.** The held-out paraphrase subset has only 21 queries, so its confidence
  intervals are wide.
- **No neural models evaluated.** Conclusions about "semantic vs keyword" apply to LSA and GloVe-SIF only.
  A modern dense retriever could change the hybrid result.
- **One change after the first full run.** The reranker's identifier features now also read identifiers
  added by query rewriting; a unit test exposed the gap. Test-split metrics were the same before and after.
- **Cross-version duplicates.** The v1.2 and v2.0 troubleshooting guides share 12 identical chunks. Use a
  version filter when only one version applies.
- **Evidence ranking only.** These metrics measure how evidence is ranked, not whether any generated
  answer is correct.

## 12. Resume bullet (reflects what was actually built and measured)

> Built a technical-documentation retrieval service (Python, FastAPI, Qdrant, BM25, RRF hybrid fusion,
> learned reranker) with section-level provenance and controlled-replacement index updates (18/18
> lifecycle and fault-injection cases verified). Created a 154-query graded golden set with a held-out
> split and bootstrap CIs. Measured that hybrid fusion alone did not beat BM25, that reranking recovered
> +0.020 nDCG@5, and that structure-aware chunking with heading context beat fixed-size chunking by
> 0.20 nDCG@5. Found and fixed a concurrency bug in embedded vector-store access.

## 13. References

- Cormack, Clarke & Büttcher (2009). Reciprocal Rank Fusion. SIGIR. https://dl.acm.org/doi/10.1145/1571941.1572114
- Arora, Liang & Ma (2017). A Simple but Tough-to-Beat Baseline for Sentence Embeddings (SIF). ICLR.
- Pennington, Socher & Manning (2014). GloVe. https://nlp.stanford.edu/projects/glove/ (PDDL)
- FastAPI https://fastapi.tiangolo.com/ · Qdrant https://qdrant.tech/documentation/ · PyMuPDF https://pymupdf.readthedocs.io/
  · rank-bm25 https://github.com/dorianbrown/rank_bm25 · Beautiful Soup · markdown-it-py · pytest

---

**Maintainer note:** keep this README in sync with `artifacts/evaluation/latest_metrics.json`. Re-run
`run_evaluation.py --save-baseline` only after a reviewed, intentional quality change.
