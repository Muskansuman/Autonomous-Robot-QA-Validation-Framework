# Index Lifecycle Verification Report

Run at 2026-12-10T19:29:25+0530 against a temporary copy of the sample corpus. **18/18 cases passed.**

| # | Case | Result |
|---|------|--------|
| 1 | initial build | PASS |
| 2 | new document added | PASS |
| 3 | unchanged document reprocessed is skipped | PASS |
| 4 | duplicate ingestion event is idempotent | PASS |
| 5 | existing document changed (controlled replacement) | PASS |
| 6 | older version arriving after newer is rejected | PASS |
| 7 | corrupt/truncated source is rejected without index changes | PASS |
| 8 | empty / near-empty document is rejected | PASS |
| 9 | unsupported file type is rejected | PASS |
| 10 | duplicate content under a different document_id is rejected | PASS |
| 11 | embedding service fails: rolled back, previous version still served | PASS |
| 12 | index write fails after vector upsert: rolled back, previous version still served | PASS |
| 13 | failure just before activation: rolled back, previous version still served | PASS |
| 14 | retry after partial failure succeeds | PASS |
| 15 | garbage-collection failure: orphans invisible, cleaned by gc_orphans | PASS |
| 16 | document removed and verified non-retrievable | PASS |
| 17 | deleting an already-deleted document is a no-op | PASS |
| 18 | concurrent retrieval during 8 updates: no errors, no mixed versions | PASS |

Final index state:

```json
{
  "active_documents": 15,
  "deleted_documents": 1,
  "active_chunks": 138,
  "orphan_chunk_rows": 0,
  "vector_points": 138,
  "keyword_index_size": 138,
  "jobs": {
    "failed": 3,
    "rejected": 5,
    "skipped_unchanged": 3,
    "succeeded": 28
  },
  "vector_keyword_consistent": true
}
```

Full per-case details (job ids, errors, counts): `index_lifecycle_report.json`.
