# Data contracts

Source of truth: `src/retrieval_platform/common/schemas.py` (pydantic).

## DocumentRecord
| Field | Meaning |
|---|---|
| document_id | stable ID from source metadata (required) |
| source_uri | path relative to the project root, or an approved source reference |
| title, document_type, product, version, published_at, updated_at | from metadata |
| content_hash | sha256 of normalised content **and** metadata; identifies a document version |
| body_hash | sha256 of normalised content only; detects duplicate content under another ID |
| status | active / deleted (deleted keeps a tombstone: ID and status only) |

## ChunkRecord
| Field | Meaning |
|---|---|
| chunk_id | `<document_id>:<section-slug-path>:chunk-NNN` (structure) or `<document_id>:fixed:chunk-NNNN` |
| section_path / section_id | heading path below the title; slug used for relevance labels |
| page_number | first page of the chunk (PDF), otherwise null |
| text | indexed text (structure chunks start with a "Title > Section" context line) |
| content_hash / document_hash | chunk text hash / parent document version hash |
| chunker_version, char_start, char_end | reproducibility and audit |

## EvidenceItem (API output)
rank, chunk_id, document_id, title, section, page, text (body without the context line), source_uri,
document_version, updated_at, score, retrieval_sources. A passage without source_uri or document_id is
never returned.

## GoldenQuery
query_id, query, category, query_form (identifier / natural_language), difficulty, has_acronym, split
(dev/test), query_set (direct/paraphrase), filters, relevant_sections {`document_id#section_id`: grade}.
