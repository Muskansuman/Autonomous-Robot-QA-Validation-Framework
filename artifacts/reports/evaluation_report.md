# Retrieval Evaluation Report

Run: 2026-12-10T14:01:53+00:00 · dataset v2 (sha256 cf5a70ef4f0d, 154 queries: 80 dev / 74 held-out test) · config fingerprint c752b93dfda2
· index 7ee54a92daa8 (15 documents, 137 chunks) · encoder `lsa-v1:d136:14243db7` · 2 CPU cores, Python 3.13.18

All numbers below were measured by `scripts/run_evaluation.py` on this run. Headline figures are the **held-out test split**; the reranker was trained and the encoder chosen on the dev split only.

## 1. Required retrieval comparison (test split)

| Configuration | Recall@5 | Precision@5 | MRR@10 | nDCG@5 | Hit@1 | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| `semantic` | 0.844 | 0.251 | 0.860 | 0.835 | 0.824 | 3.41 | 3.93 |
| `keyword_bm25` | 0.873 | 0.257 | 0.865 | 0.848 | 0.824 | 0.25 | 0.46 |
| `hybrid_rrf` | 0.830 | 0.246 | 0.857 | 0.828 | 0.811 | 4.08 | 4.31 |
| `hybrid+rewrite` | 0.857 | 0.254 | 0.850 | 0.836 | 0.797 | 4.01 | 8.02 |
| `hybrid+rerank` | 0.868 | 0.257 | 0.866 | 0.847 | 0.824 | 5.25 | 5.77 |
| `hybrid+rewrite+rerank` | 0.868 | 0.257 | 0.866 | 0.847 | 0.824 | 5.62 | 9.92 |

Precision@5 is bounded by the number of relevant sections per query (test mean 1.58), so its ceiling on this label set is about 0.32.

### By query set (test split)

| Configuration | Direct R@5 (n=53) | Direct nDCG@5 | Paraphrase R@5 (n=21) | Paraphrase MRR@10 | Paraphrase nDCG@5 |
|---|---|---|---|---|---|
| `semantic` | 0.942 | 0.950 | 0.595 | 0.572 | 0.546 |
| `keyword_bm25` | 0.945 | 0.943 | 0.691 | 0.608 | 0.607 |
| `hybrid_rrf` | 0.932 | 0.940 | 0.571 | 0.579 | 0.545 |
| `hybrid+rewrite` | 0.951 | 0.942 | 0.619 | 0.587 | 0.569 |
| `hybrid+rerank` | 0.948 | 0.954 | 0.667 | 0.583 | 0.578 |
| `hybrid+rewrite+rerank` | 0.948 | 0.954 | 0.667 | 0.583 | 0.578 |

### Dev split (for reference; used for tuning)

| Configuration | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|
| `semantic` | 0.854 | 0.847 | 0.831 |
| `keyword_bm25` | 0.841 | 0.841 | 0.823 |
| `hybrid_rrf` | 0.848 | 0.852 | 0.833 |
| `hybrid+rewrite` | 0.841 | 0.866 | 0.834 |
| `hybrid+rerank` | 0.851 | 0.847 | 0.828 |
| `hybrid+rewrite+rerank` | 0.851 | 0.853 | 0.832 |

## 2. Statistical comparison (paired bootstrap, test split, 5,000 resamples)

| Comparison (A vs B = A minus B) | Metric | Mean diff | 95% CI | Wins/Losses | CI excludes 0 |
|---|---|---|---|---|---|
| hybrid_rrf vs semantic | ndcg@5 | -0.0076 | [-0.0223, +0.0038] | 2/5 | no |
| hybrid_rrf vs semantic | recall@5 | -0.0135 | [-0.0338, +0.0000] | 0/2 | no |
| hybrid_rrf vs keyword_bm25 | ndcg@5 | -0.0201 | [-0.0446, +0.0024] | 5/9 | no |
| hybrid_rrf vs keyword_bm25 | recall@5 | -0.0428 | [-0.0901, -0.0045] | 1/5 | yes |
| hybrid+rewrite vs hybrid_rrf | ndcg@5 | +0.0082 | [-0.0096, +0.0291] | 5/3 | no |
| hybrid+rewrite vs hybrid_rrf | recall@5 | +0.0270 | [+0.0000, +0.0608] | 3/0 | no |
| hybrid+rerank vs hybrid_rrf | ndcg@5 | +0.0196 | [+0.0037, +0.0399] | 9/1 | yes |
| hybrid+rerank vs hybrid_rrf | recall@5 | +0.0383 | [+0.0045, +0.0811] | 4/0 | yes |
| hybrid+rewrite+rerank vs hybrid_rrf | ndcg@5 | +0.0196 | [+0.0037, +0.0399] | 9/1 | yes |
| hybrid+rewrite+rerank vs hybrid_rrf | recall@5 | +0.0383 | [+0.0045, +0.0811] | 4/0 | yes |
| hybrid+rerank vs keyword_bm25 | ndcg@5 | -0.0005 | [-0.0287, +0.0272] | 9/6 | no |
| hybrid+rerank vs keyword_bm25 | recall@5 | -0.0045 | [-0.0495, +0.0405] | 3/3 | no |

## 3. Supplementary experiments

### Embedding model (dev-split selection)

| Encoder (semantic-only, dev) | Recall@5 | MRR@10 | nDCG@5 |
|---|---|---|---|
| `glove-sif:glove-wiki-gigaword-100@200k+pc:338e355f` | 0.593 | 0.572 | 0.552 |
| `lsa-v1:d136:14243db7` | 0.854 | 0.847 | 0.831 |

Chosen: **lsa**. With the alternative encoder on the test split: semantic[glove_sif] nDCG@5 = 0.593, hybrid_rrf[glove_sif] nDCG@5 = 0.762; BM25 with query rewriting: nDCG@5 = 0.841 (paraphrase subset 0.631).

### Chunking strategy

| Strategy | Chunks | Mean chars | Semantic nDCG@5 | BM25 nDCG@5 | Hybrid nDCG@5 | Hybrid nDCG@5 (all paraphrase) |
|---|---|---|---|---|---|---|
| structure (max 1200 chars, heading context) | 137 | 389.3 | 0.835 | 0.848 | 0.828 | 0.578 |
| structure without heading context | 137 | 310.0 | 0.755 | 0.831 | 0.767 | 0.578 |
| fixed 500 chars / 100 overlap | 119 | 466.7 | 0.627 | 0.671 | 0.629 | 0.460 |
| fixed 800 chars / 200 overlap | 78 | 743.1 | 0.517 | 0.544 | 0.521 | 0.351 |

Caveat: relevance is labelled per section, and a fixed-size chunk is credited to the single section it overlaps most. A fixed window that straddles two sections gets credit for only one, which biases this comparison toward structure-aware chunking.

### RRF k sensitivity (hybrid, no rerank)

| k | Dev nDCG@5 | Test nDCG@5 | Test Recall@5 |
|---|---|---|---|
| 1 | 0.833 | 0.828 | 0.830 |
| 10 | 0.833 | 0.828 | 0.830 |
| 30 | 0.833 | 0.828 | 0.830 |
| 60 | 0.833 | 0.828 | 0.830 |
| 100 | 0.833 | 0.828 | 0.830 |
| 300 | 0.833 | 0.828 | 0.830 |

k = 60 was fixed before evaluation (value from Cormack et al., 2009). Changing k reorders results for some queries (12 of 154 queries change their top-5 order between k = 1 and k = 60), but only among non-relevant results ranked below the relevant ones, so no metric moves on this corpus.

## 4. Evaluation slices (test split, nDCG@5)

**query_set**

| query_set | n | semantic | keyword_bm25 | hybrid_rrf | hybrid+rerank |
|---|---|---|---|---|---|
| direct | 53 | 0.950 | 0.943 | 0.940 | 0.954 |
| paraphrase | 21 | 0.546 | 0.607 | 0.545 | 0.578 |

**category**

| category | n | semantic | keyword_bm25 | hybrid_rrf | hybrid+rerank |
|---|---|---|---|---|---|
| alarm | 15 | 0.715 | 0.701 | 0.710 | 0.741 |
| concept | 7 | 1.000 | 1.000 | 1.000 | 1.000 |
| configuration | 11 | 0.909 | 0.933 | 0.900 | 0.897 |
| error_message | 7 | 0.928 | 0.930 | 0.928 | 0.948 |
| procedure | 6 | 0.822 | 0.917 | 0.844 | 0.844 |
| troubleshooting | 28 | 0.809 | 0.819 | 0.791 | 0.822 |

**query_form**

| query_form | n | semantic | keyword_bm25 | hybrid_rrf | hybrid+rerank |
|---|---|---|---|---|---|
| identifier | 13 | 0.953 | 0.949 | 0.953 | 0.953 |
| natural_language | 61 | 0.810 | 0.826 | 0.801 | 0.825 |

**difficulty**

| difficulty | n | semantic | keyword_bm25 | hybrid_rrf | hybrid+rerank |
|---|---|---|---|---|---|
| easy | 26 | 0.972 | 0.942 | 0.958 | 0.972 |
| hard | 27 | 0.641 | 0.690 | 0.632 | 0.657 |
| medium | 21 | 0.916 | 0.935 | 0.918 | 0.938 |

**has_acronym**

| has_acronym | n | semantic | keyword_bm25 | hybrid_rrf | hybrid+rerank |
|---|---|---|---|---|---|
| no | 51 | 0.772 | 0.805 | 0.775 | 0.792 |
| yes | 23 | 0.975 | 0.942 | 0.945 | 0.969 |

**metadata_filter**

| metadata_filter | n | semantic | keyword_bm25 | hybrid_rrf | hybrid+rerank |
|---|---|---|---|---|---|
| filtered | 2 | 0.623 | 0.623 | 0.623 | 0.657 |
| unfiltered | 72 | 0.841 | 0.854 | 0.833 | 0.853 |

**product**

| product | n | semantic | keyword_bm25 | hybrid_rrf | hybrid+rerank |
|---|---|---|---|---|---|
| nx300 | 5 | 1.000 | 0.926 | 1.000 | 1.000 |
| nx500 | 69 | 0.823 | 0.842 | 0.815 | 0.836 |

## 5. Latency (test split, per stage mean, ms)

| Configuration | validation | rewrite | embedding | vector_search | keyword_search | fusion | rerank | policy_and_packaging | total |
|---|---|---|---|---|---|---|---|---|---|
| `semantic` | 0.01 | 0.00 | 1.43 | 1.78 | 0.00 | 0.01 | 0.00 | 0.10 | 3.36 |
| `keyword_bm25` | 0.00 | 0.00 | 0.00 | 0.00 | 0.18 | 0.01 | 0.00 | 0.06 | 0.27 |
| `hybrid_rrf` | 0.01 | 0.00 | 1.48 | 2.04 | 0.35 | 0.07 | 0.00 | 0.11 | 4.10 |
| `hybrid+rewrite` | 0.00 | 0.06 | 1.84 | 2.49 | 0.47 | 0.08 | 0.00 | 0.10 | 5.09 |
| `hybrid+rerank` | 0.00 | 0.00 | 1.45 | 1.89 | 0.35 | 0.06 | 1.38 | 0.10 | 5.26 |
| `hybrid+rewrite+rerank` | 0.00 | 0.06 | 2.28 | 2.32 | 0.43 | 0.07 | 1.28 | 0.09 | 6.56 |

In-process timings on 2 CPU cores for a 137-chunk index, excluding HTTP overhead. They show the relative cost of each stage, not production latency.

## 6. Reranker

logistic-regression feature reranker, trained on 80 dev queries (2361 query-candidate pairs, 132 positive). Standardised feature weights:

| Feature | Weight |
|---|---|
| dense_sim | 1.12 |
| heading_coverage | 0.495 |
| inv_rank_dense | 0.422 |
| log_len | 0.31 |
| bm25_norm | 0.277 |
| bigram_coverage | -0.213 |
| term_coverage | 0.202 |
| rrf_norm | -0.2 |
| id_exact_match | 0.1 |
| id_in_heading | 0.1 |
| inv_rank_bm25 | 0.06 |
| id_query_no_match | -0.016 |

## 7. Regression gate

Status: **baseline_saved**. Baseline: `artifacts/evaluation/baseline_metrics.json` (test split). Thresholds: Recall@5, MRR, and nDCG@5 may each drop at most 0.03.

## 8. Index lifecycle verification

**18/18 operational cases passed** (`scripts/lifecycle_demo.py`).

| Case | Result |
|---|---|
| initial build | PASS |
| new document added | PASS |
| unchanged document reprocessed is skipped | PASS |
| duplicate ingestion event is idempotent | PASS |
| existing document changed (controlled replacement) | PASS |
| older version arriving after newer is rejected | PASS |
| corrupt/truncated source is rejected without index changes | PASS |
| empty / near-empty document is rejected | PASS |
| unsupported file type is rejected | PASS |
| duplicate content under a different document_id is rejected | PASS |
| embedding service fails: rolled back, previous version still served | PASS |
| index write fails after vector upsert: rolled back, previous version still served | PASS |
| failure just before activation: rolled back, previous version still served | PASS |
| retry after partial failure succeeds | PASS |
| garbage-collection failure: orphans invisible, cleaned by gc_orphans | PASS |
| document removed and verified non-retrievable | PASS |
| deleting an already-deleted document is a no-op | PASS |
| concurrent retrieval during 8 updates: no errors, no mixed versions | PASS |

## 9. Limitations

- Small, synthetic corpus: 15 documents, 137 chunks, written for this project and describing a fictional product. Absolute scores will not transfer to a real documentation set.
- One author wrote both the documents and the queries, and labelled relevance alone, with no second reviewer. The direct query set reuses documentation vocabulary heavily and saturates (~0.95 nDCG@5).
- The paraphrase set (44 queries) was added after the first run showed saturation. It is reported as its own slice, and its test half has only 21 queries, so confidence intervals are wide.
- No pretrained sentence-transformer or cross-encoder could be downloaded in the build environment. 'Semantic' retrieval is a corpus-fitted LSA model (or pretrained GloVe-SIF), and the reranker is a feature-based logistic regression. Both plug into the same interfaces as a real model.
- One code change came after the first full run: the reranker's identifier features now also read identifiers added by query rewriting. A unit test exposed the gap. Test-split metrics were the same before and after.
- Retrieval metrics measure evidence ranking only. They do not show that any generated answer is correct.
