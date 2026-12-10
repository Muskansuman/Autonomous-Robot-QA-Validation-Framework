"""Ranking metrics over a ranked list of chunks with section-level graded labels.

A chunk inherits the grade of the section it belongs to (`document_id#section_id`).

* Precision@K - fraction of the top K chunks whose section is relevant (grade > 0).
* Recall@K    - fraction of labelled relevant sections covered by the top K chunks.
* Hit@K       - 1 if any relevant chunk is in the top K.
* MRR@K       - reciprocal rank of the first relevant chunk within the top K; 0 if none.
* nDCG@K      - gain (2^grade - 1), discount 1/log2(rank + 1). A section's gain is
                counted only for its first chunk in the ranking, so returning the
                same section twice is not rewarded. The ideal DCG ranks labelled
                sections by grade.
"""
from __future__ import annotations

import math


def section_key(chunk_id_to_section: dict[str, str], chunk_id: str) -> str:
    return chunk_id_to_section[chunk_id]


def grades_for(ranking: list[str], chunk_section: dict[str, str], rel: dict[str, int]) -> list[tuple[str, int]]:
    return [(chunk_section[c], rel.get(chunk_section[c], 0)) for c in ranking]


def precision_at_k(graded: list[tuple[str, int]], k: int) -> float:
    return sum(1 for _, g in graded[:k] if g > 0) / k


def recall_at_k(graded: list[tuple[str, int]], rel: dict[str, int], k: int) -> float:
    relevant = {s for s, g in rel.items() if g > 0}
    if not relevant:
        return 0.0
    return len({s for s, g in graded[:k] if g > 0}) / len(relevant)


def hit_at_k(graded: list[tuple[str, int]], k: int) -> float:
    return float(any(g > 0 for _, g in graded[:k]))


def mrr_at_k(graded: list[tuple[str, int]], k: int) -> float:
    for i, (_, g) in enumerate(graded[:k], start=1):
        if g > 0:
            return 1.0 / i
    return 0.0


def ndcg_at_k(graded: list[tuple[str, int]], rel: dict[str, int], k: int) -> float:
    seen: set[str] = set()
    dcg = 0.0
    for i, (s, g) in enumerate(graded[:k], start=1):
        if g > 0 and s not in seen:
            dcg += (2 ** g - 1) / math.log2(i + 1)
        seen.add(s)
    ideal = sorted((g for g in rel.values() if g > 0), reverse=True)[:k]
    idcg = sum((2 ** g - 1) / math.log2(i + 1) for i, g in enumerate(ideal, start=1))
    return dcg / idcg if idcg else 0.0


def query_metrics(ranking: list[str], chunk_section: dict[str, str], rel: dict[str, int],
                  k_values: list[int], mrr_k: int = 10) -> dict[str, float]:
    graded = grades_for(ranking, chunk_section, rel)
    out = {f"mrr@{mrr_k}": mrr_at_k(graded, mrr_k)}
    for k in k_values:
        out[f"precision@{k}"] = precision_at_k(graded, k)
        out[f"recall@{k}"] = recall_at_k(graded, rel, k)
        out[f"hit@{k}"] = hit_at_k(graded, k)
        out[f"ndcg@{k}"] = ndcg_at_k(graded, rel, k)
    out["empty_result"] = float(len(ranking) == 0)
    return out


def mean_metrics(rows: list[dict[str, float]]) -> dict[str, float]:
    if not rows:
        return {}
    keys = rows[0].keys()
    return {k: sum(r[k] for r in rows) / len(rows) for k in keys}
