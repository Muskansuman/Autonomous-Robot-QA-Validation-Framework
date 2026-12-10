"""Convert the authored golden-set YAML into versioned JSONL, validate every label
against the corpus, and assign a stratified dev/test split.

Split policy: within each (query set, category) group, queries are ordered by id and alternately
assigned to dev and test. The dev split may be used for tuning (e.g. training
the reranker); the test split is held out and only used for reporting.

Usage: python scripts/build_golden_set.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retrieval_platform.chunking.chunker import split_sections  # noqa: E402
from retrieval_platform.common.schemas import GoldenQuery  # noqa: E402
from retrieval_platform.ingestion.normalizer import normalize_document  # noqa: E402
from retrieval_platform.ingestion.parsers import parse_file  # noqa: E402

SOURCES = [(ROOT / "data" / "golden_queries" / "golden_queries_v1.src.yaml", "direct"),
           (ROOT / "data" / "golden_queries" / "golden_queries_v2_paraphrase.src.yaml", "paraphrase")]
OUT = ROOT / "data" / "golden_queries" / "golden_queries_v2.jsonl"
TSG_VERSIONS = {"1.2": "nx500-tsg-v1.2", "2.0": "nx500-tsg-v2.0"}


def corpus_sections() -> dict[str, dict]:
    out = {}
    for p in sorted((ROOT / "data" / "sample_docs").iterdir()):
        d = normalize_document(parse_file(p))
        for s in split_sections(d):
            out[f"{d.metadata['document_id']}#{s.section_id}"] = {
                "product": str(d.metadata.get("product")), "version": str(d.metadata.get("version"))}
    return out


def main() -> int:
    raw = []
    for src, qset in SOURCES:
        for q in yaml.safe_load(src.read_text())["queries"]:
            raw.append({**q, "set": qset})
    sections = corpus_sections()
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for q in raw:
        by_cat[(q["set"], q["cat"])].append(q)
    split_of = {}
    for cat, qs in by_cat.items():
        for i, q in enumerate(sorted(qs, key=lambda x: x["id"])):
            split_of[q["id"]] = "dev" if i % 2 == 0 else "test"

    errors, rows = [], []
    for q in raw:
        filters = q.get("filters", {})
        rel: dict[str, int] = {}
        for key, grade in q["rel"].items():
            if key.startswith("TSG:"):
                versions = [filters["version"]] if "version" in filters else list(TSG_VERSIONS)
                keys = [f"{TSG_VERSIONS[v]}#{key[4:]}" for v in versions if v in TSG_VERSIONS]
            else:
                keys = [key]
            for k in keys:
                if k not in sections:
                    errors.append(f"{q['id']}: unknown section {k}")
                    continue
                meta = sections[k]
                if any(meta.get(f) != str(v) for f, v in filters.items()):
                    errors.append(f"{q['id']}: labelled section {k} is excluded by filters {filters}")
                rel[k] = max(rel.get(k, 0), grade)
        gq = GoldenQuery(query_id=q["id"], query=q["q"], category=q["cat"],
                         query_form="identifier" if q["form"] == "id" else "natural_language",
                         difficulty=q["diff"], has_acronym=bool(q.get("acr", False)),
                         split=split_of[q["id"]], query_set=q["set"], filters=filters, relevant_sections=rel)
        rows.append(gq)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    OUT.write_text("\n".join(r.model_dump_json() for r in rows) + "\n")
    print(f"Wrote {len(rows)} queries to {OUT}")
    print("split:", Counter(r.split for r in rows))
    print("category:", Counter(r.category for r in rows))
    print("query_set x split:", Counter((r.query_set, r.split) for r in rows))
    print("form:", Counter(r.query_form for r in rows), "difficulty:", Counter(r.difficulty for r in rows))
    print("labelled sections:", sum(len(r.relevant_sections) for r in rows),
          "grade-2:", sum(v == 2 for r in rows for v in r.relevant_sections.values()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
