# Index operations

## Update (ingest) protocol
1. **Prepare** – parse, normalise, validate, build the record and chunk. No writes yet.
2. **Compare** – if `content_hash == active_hash`, return `skipped_unchanged` (idempotent; duplicate events are harmless).
3. **Order check** – if the incoming `updated_at` is older than the indexed one, reject it as `stale_version`.
4. **Stage** – embed, upsert vectors (point ID includes the new hash) and write chunk rows. These are invisible.
5. **Activate** – one SQLite transaction sets `active_hash` = new hash.
6. **GC** – delete vectors and rows of other hashes for this document. A failure here leaves invisible
   orphans; `gc_orphans()` removes them later.
7. **Verify** – vector count and chunk-store count equal the expected count, and a sample chunk retrieves itself.
8. **Audit** – job row (status, details, timings, encoder and chunker versions) and an event row.

Any failure in 4–5 rolls back the staged rows and vectors for the new hash. The previous version stays served.

## Deletion
Delete vectors (by document filter), delete chunk rows, mark the document deleted (tombstone only),
rebuild read views, then verify with up to 3 probe queries (dense and BM25) that no chunk of the
document is returned. Probe texts are held in memory only and are not retained.

## Health indicators (`GET /v1/index/stats`)
active documents and chunks, deleted documents, orphan chunk rows, vector points, keyword index size,
duplicate chunk texts, job status counts, last successful ingestion time and age, newest source
`updated_at`, vector/keyword consistency flag, index version and encoder ID.

## Verified cases
See `artifacts/reports/index_lifecycle_report.md`: new, changed, unchanged, duplicate event, older
version, corrupt file, empty file, unsupported type, duplicate content, failure at embed / chunk store /
activation, retry, GC failure, deletion, double deletion, and concurrent reads during 8 updates (18/18).
