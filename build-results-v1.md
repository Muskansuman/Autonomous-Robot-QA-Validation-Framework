# Build results v1 (2026-12-10)

Implemented the full plan: ingestion (PDF/HTML/MD), structure-aware + fixed chunking, LSA/GloVe-SIF encoders, Qdrant + BM25, RRF, rule-based rewriting, logistic-regression reranker, evidence packaging, FastAPI, observability, controlled-replacement index lifecycle, evaluation with bootstrap CIs, regression gate, CI.

Corpus: 15 synthetic documents (fictional NX-500/NX-300), 137 chunks. Golden set v2: 154 queries (110 direct + 44 paraphrase), 80 dev / 74 test.

Test split (n=74), nDCG@5: semantic(LSA) 0.835, BM25 0.848, hybrid RRF 0.828, +rewrite 0.836, +rerank 0.847, +rewrite+rerank 0.847.
- Hybrid did not beat BM25 (−0.020, CI [−0.045, +0.002]); Recall@5 lower (−0.043, CI [−0.090, −0.005]).
- Reranker vs hybrid: +0.020 nDCG@5 (CI [+0.004, +0.040]); ties BM25.
- Paraphrase test subset (n=21): best nDCG@5 ~0.61 (BM25), 0.63 with BM25+rewrite; direct queries ~0.95.
- Chunking (hybrid nDCG@5): structure+heading context 0.828, no heading context 0.767, fixed-500 0.629, fixed-800 0.521.
- GloVe-SIF dev nDCG@5 0.552 vs LSA 0.831 (LSA selected on dev). RRF k (1–300): no metric change.
- Lifecycle: 18/18 cases pass; found/fixed Qdrant local-mode concurrency bug.

Deviations: no Sentence Transformers / cross-encoder (model hub blocked in build env); HTML report instead of Streamlit; no MLflow.
