"""Golden dataset loading and slice definitions."""
from __future__ import annotations

import hashlib
from pathlib import Path

from retrieval_platform.common.schemas import GoldenQuery


def load_golden(path: Path) -> list[GoldenQuery]:
    rows = [GoldenQuery.model_validate_json(line) for line in Path(path).read_text().splitlines() if line.strip()]
    ids = [r.query_id for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate query_id in golden set")
    return rows


def dataset_fingerprint(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]


def slice_values(q: GoldenQuery) -> dict[str, str]:
    products = {s.split("#")[0].split("-")[0] for s in q.relevant_sections}
    return {
        "query_set": q.query_set,
        "category": q.category,
        "query_form": q.query_form,
        "difficulty": q.difficulty,
        "has_acronym": "yes" if q.has_acronym else "no",
        "metadata_filter": "filtered" if q.filters else "unfiltered",
        "product": "nx300" if products == {"nx300"} else "nx500",
        "multi_part": "yes" if (" and how" in q.query or ";" in q.query or " and what" in q.query) else "no",
    }
