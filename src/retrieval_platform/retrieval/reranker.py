"""Second-stage reranking.

`FeatureReranker` is a pointwise logistic-regression reranker over query-chunk
features (lexical coverage, heading match, exact identifier match, dense
similarity, first-stage ranks). It is trained only on the *dev* split of the
golden set and evaluated on the held-out *test* split.

It is a stand-in for a cross-encoder: a cross-encoder (e.g.
cross-encoder/ms-marco-MiniLM-L-6-v2) can be plugged in through the same
`score(query, candidates)` interface when model weights are available.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from retrieval_platform.common.schemas import ChunkRecord
from retrieval_platform.common.text import find_identifiers, tokenize, word_tokens

FEATURES = [
    "rrf_norm", "bm25_norm", "dense_sim", "inv_rank_bm25", "inv_rank_dense", "term_coverage",
    "heading_coverage", "bigram_coverage", "id_exact_match", "id_in_heading", "id_query_no_match", "log_len",
]


@dataclass
class Candidate:
    chunk: ChunkRecord
    rrf: float
    bm25: float = 0.0
    dense: float = 0.0
    rank_bm25: int | None = None
    rank_dense: int | None = None


def _bigrams(tokens: list[str]) -> set[tuple[str, str]]:
    return set(zip(tokens, tokens[1:]))


def featurize(query: str, cands: list[Candidate], variants: list[str] | None = None) -> np.ndarray:
    """Lexical features use the original query only (so rewriting cannot cause
    drift in coverage scores); identifier features use identifiers found in the
    original query *and* its rewritten variants (e.g. "alarm 3012" -> NX-ALM-3012)."""
    q_words = [t for t in word_tokens(query)]
    q_set = set(q_words)
    q_bi = _bigrams(q_words)
    q_ids = list(dict.fromkeys(i.lower().lstrip("%") for v in [query, *(variants or [])]
                               for i in find_identifiers(v)))
    max_rrf = max((c.rrf for c in cands), default=1.0) or 1.0
    max_bm = max((c.bm25 for c in cands), default=1.0) or 1.0
    rows = []
    for c in cands:
        body_words = word_tokens(c.chunk.text)
        body = set(body_words)
        heading = set(word_tokens(" ".join(c.chunk.section_path)))
        text_l = c.chunk.text.lower()
        head_l = " ".join(c.chunk.section_path).lower()
        id_match = float(any(i in text_l for i in q_ids)) if q_ids else 0.0
        rows.append([
            c.rrf / max_rrf,
            c.bm25 / max_bm,
            c.dense,
            1.0 / (1 + c.rank_bm25) if c.rank_bm25 is not None else 0.0,
            1.0 / (1 + c.rank_dense) if c.rank_dense is not None else 0.0,
            len(q_set & body) / len(q_set) if q_set else 0.0,
            len(q_set & heading) / len(q_set) if q_set else 0.0,
            len(q_bi & _bigrams(body_words)) / len(q_bi) if q_bi else 0.0,
            id_match,
            float(any(i in head_l for i in q_ids)) if q_ids else 0.0,
            float(bool(q_ids) and not id_match),
            math.log1p(len(c.chunk.text)) / 8.0,
        ])
    return np.asarray(rows, dtype=np.float32)


class FeatureReranker:
    def __init__(self, coef: np.ndarray, intercept: float, mean: np.ndarray, std: np.ndarray, meta: dict | None = None):
        self.coef, self.intercept, self.mean, self.std = coef, intercept, mean, std
        self.meta = meta or {}

    def score(self, query: str, cands: list[Candidate], variants: list[str] | None = None) -> np.ndarray:
        if not cands:
            return np.zeros(0)
        x = (featurize(query, cands, variants) - self.mean) / self.std
        return x @ self.coef + self.intercept

    def rerank(self, query: str, cands: list[Candidate], variants: list[str] | None = None
               ) -> list[tuple[Candidate, float]]:
        s = self.score(query, cands, variants)
        order = sorted(range(len(cands)), key=lambda i: (-s[i], cands[i].chunk.chunk_id))
        return [(cands[i], float(s[i])) for i in order]

    # ------------------------------------------------------------ persistence
    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"features": FEATURES, "coef": self.coef.tolist(), "intercept": self.intercept,
                                    "mean": self.mean.tolist(), "std": self.std.tolist(), "meta": self.meta},
                                   indent=2))

    @classmethod
    def load(cls, path: Path) -> "FeatureReranker":
        d = json.loads(Path(path).read_text())
        if d["features"] != FEATURES:
            raise ValueError("reranker feature set does not match this code version")
        return cls(np.array(d["coef"], dtype=np.float32), float(d["intercept"]),
                   np.array(d["mean"], dtype=np.float32), np.array(d["std"], dtype=np.float32), d.get("meta"))

    @classmethod
    def train(cls, examples: list[tuple[str, list[Candidate], list[int]]], C: float = 1.0, meta: dict | None = None
              ) -> "FeatureReranker":
        from sklearn.linear_model import LogisticRegression
        xs, ys = [], []
        for query, cands, labels in examples:
            if cands:
                xs.append(featurize(query, cands)); ys.extend(labels)
        x = np.vstack(xs)
        y = np.asarray(ys)
        mean, std = x.mean(0), x.std(0)
        std[std == 0] = 1.0
        lr = LogisticRegression(C=C, class_weight="balanced", max_iter=2000, random_state=0)
        lr.fit((x - mean) / std, y)
        meta = {**(meta or {}), "train_rows": int(len(y)), "positives": int(y.sum()), "C": C}
        return cls(lr.coef_[0].astype(np.float32), float(lr.intercept_[0]), mean, std, meta)
