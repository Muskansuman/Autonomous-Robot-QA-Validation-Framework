"""Reciprocal Rank Fusion (Cormack, Clarke & Buettcher, SIGIR 2009).

RRF(d) = sum over ranked lists r of  w_r / (k + rank_r(d)),  rank starting at 1.
k = 60 is the value used in the original paper and is the configured default.
"""
from __future__ import annotations


def rrf(ranked_lists: dict[str, list[str]], k: int = 60, weights: dict[str, float] | None = None
        ) -> list[tuple[str, float, list[str]]]:
    scores: dict[str, float] = {}
    sources: dict[str, list[str]] = {}
    for name, ids in ranked_lists.items():
        w = (weights or {}).get(name, 1.0)
        seen = set()
        for rank, doc_id in enumerate(ids, start=1):
            if doc_id in seen:      # ignore duplicates within one list
                continue
            seen.add(doc_id)
            scores[doc_id] = scores.get(doc_id, 0.0) + w / (k + rank)
            sources.setdefault(doc_id, []).append(name)
    # deterministic tie-break on id
    return sorted(((d, s, sources[d]) for d, s in scores.items()), key=lambda x: (-x[1], x[0]))
