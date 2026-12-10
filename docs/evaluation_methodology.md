# Evaluation methodology

## Dataset
- 154 queries: 110 direct (v1) and 44 paraphrase (v2 extension). The extension was written after v1
  saturated and is reported separately.
- Categories: troubleshooting 57, alarm 31, configuration 22, error_message 16, concept 15, procedure 13.
  There are 24 identifier-form queries. 6 queries carry metadata filters.
- Split: within each (query set, category) group, queries ordered by ID alternate dev/test.
  Dev has 80 queries and test has 74.

## Relevance policy
- Labels are per section. Grade 2 means the section directly answers the query; grade 1 means it holds
  useful supporting evidence (a related alarm, a syslog message, the configuration behind a symptom).
- When the same section exists in two document versions and no version filter applies, both are relevant.
- Every label is validated against the parsed corpus, and must be consistent with the query's filters.
- Single annotator. Ambiguous cases were resolved by adding the section as grade 1 rather than
  leaving it out.

## Metrics
Defined in `evaluation/metrics.py`: Precision@K, Recall@K (over sections), Hit@K, MRR@10 (0 if no relevant
result in the top 10), and nDCG@K with gain 2^g − 1. A section's gain counts only once, so duplicate
chunks are not rewarded. Rankings are evaluated to depth 10.

## Protocol
1. Encoder chosen on dev (semantic-only nDCG@5).
2. Reranker trained on dev candidates (hybrid top 30), labels = section relevance > 0.
3. RRF k = 60 and all rewriting rules fixed before evaluation; k sensitivity is reported, not tuned.
4. Headline = test split. Paired bootstrap (5,000 resamples, seed 7) for differences.
5. Regression gate: test-split Recall@5, MRR@10 and nDCG@5 may each drop at most 0.03 from
   `baseline_metrics.json`.

## Known biases
- Section-level labels favour structure-aware chunking (a fixed window is credited to one section only).
- The author of the documents also wrote the queries.
- Small test slices (paraphrase test n = 21).
