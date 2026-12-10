"""Embedding encoders behind one interface.

* SentenceTransformerEncoder - preferred when a model can be loaded (needs the model
  hub or a local copy). Not available in the environment used for the measured
  results in this repository.
* GloveSIFEncoder - pretrained GloVe 100d word vectors combined with Smooth
  Inverse Frequency weighting and common-component removal (Arora et al., 2017).
  A pinned, pretrained, general-domain sentence embedding that runs on CPU.
* LSAEncoder - TF-IDF + truncated SVD fitted on the corpus (domain-specific but
  learned from a very small corpus).

All encoders return L2-normalised float32 vectors so cosine similarity == dot product.
Fitted state is frozen and versioned: documents added later are encoded with the
same model, so incremental indexing does not silently change the vector space.
"""
from __future__ import annotations

import json
import math
import pickle
from pathlib import Path

import numpy as np

from retrieval_platform.common.config import PROJECT_ROOT, sha256_bytes
from retrieval_platform.common.text import tokenize, word_tokens


def _l2(x: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(x, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (x / n).astype(np.float32)


class BaseEncoder:
    model_id: str = "base"
    dim: int = 0

    def fit(self, texts: list[str]) -> "BaseEncoder":
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        raise NotImplementedError

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as fh:
            pickle.dump(self, fh)

    @staticmethod
    def load(path: Path) -> "BaseEncoder":
        with path.open("rb") as fh:
            return pickle.load(fh)  # noqa: S301 - only loads files this service wrote

    @property
    def fingerprint(self) -> str:
        return self.model_id


class GloveSIFEncoder(BaseEncoder):
    def __init__(self, model_dir: Path | None = None, a: float = 1e-3, remove_pc: bool = True):
        model_dir = model_dir or PROJECT_ROOT / "models" / "glove-100d-200k"
        manifest = json.loads((model_dir / "manifest.json").read_text())
        self.vectors = np.load(model_dir / "vectors.npy").astype(np.float32)
        vocab = (model_dir / "vocab.txt").read_text(encoding="utf-8").split("\n")
        self.index = {w: i for i, w in enumerate(vocab)}
        # Vocabulary is frequency ordered; estimate unigram probability with Zipf's law.
        harmonic = math.log(len(vocab)) + 0.5772
        self.weights = (a / (a + 1.0 / ((np.arange(len(vocab)) + 1) * harmonic))).astype(np.float32)
        self.dim = self.vectors.shape[1]
        self.remove_pc = remove_pc
        self.pc: np.ndarray | None = None
        self.model_dir, self.a = model_dir, a
        self.model_id = f"glove-sif:{manifest['model_id']}"

    def __getstate__(self):
        # Persist only the fitted state; the word vectors are reloaded from model_dir.
        return {"model_dir": str(self.model_dir), "a": self.a, "remove_pc": self.remove_pc,
                "pc": self.pc, "model_id": self.model_id}

    def __setstate__(self, state):
        self.__init__(Path(state["model_dir"]), state["a"], state["remove_pc"])
        self.pc, self.model_id = state["pc"], state["model_id"]

    def _raw(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            ids = [self.index[t] for t in word_tokens(text) if t in self.index]
            if ids:
                w = self.weights[ids][:, None]
                out[row] = (self.vectors[ids] * w).sum(0) / len(ids)
        return out

    def fit(self, texts: list[str]) -> "GloveSIFEncoder":
        if self.remove_pc and len(texts) > 2:
            x = self._raw(texts)
            _, _, vt = np.linalg.svd(x - 0, full_matrices=False)
            self.pc = vt[0:1]
            self.model_id += f"+pc:{sha256_bytes(self.pc.tobytes())[7:15]}"
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        x = self._raw(texts)
        if self.pc is not None:
            x = x - (x @ self.pc.T) * self.pc
        return _l2(x)


class LSAEncoder(BaseEncoder):
    def __init__(self, dimensions: int = 192, random_state: int = 42, version: str = "lsa-v1"):
        self.dimensions, self.random_state, self.version = dimensions, random_state, version
        self.vectorizer = None
        self.svd = None
        self.model_id = version

    def fit(self, texts: list[str]) -> "LSAEncoder":
        from sklearn.decomposition import TruncatedSVD
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.vectorizer = TfidfVectorizer(tokenizer=tokenize, lowercase=False, token_pattern=None,
                                          sublinear_tf=True, ngram_range=(1, 2), min_df=1)
        m = self.vectorizer.fit_transform(texts)
        k = max(2, min(self.dimensions, m.shape[0] - 1, m.shape[1] - 1))
        self.svd = TruncatedSVD(n_components=k, random_state=self.random_state).fit(m)
        self.dim = k
        self.model_id = f"{self.version}:d{k}:{sha256_bytes(self.svd.components_.tobytes())[7:15]}"
        return self

    def encode(self, texts: list[str]) -> np.ndarray:
        if self.svd is None:
            raise RuntimeError("LSAEncoder must be fitted before encoding")
        return _l2(self.svd.transform(self.vectorizer.transform(texts)))


class SentenceTransformerEncoder(BaseEncoder):
    def __init__(self, model_name: str):
        from sentence_transformers import SentenceTransformer  # optional dependency
        self.model = SentenceTransformer(model_name)
        self.dim = self.model.get_sentence_embedding_dimension()
        self.model_id = f"st:{model_name}"

    def encode(self, texts: list[str]) -> np.ndarray:
        return self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)

    def __getstate__(self):
        raise TypeError("SentenceTransformerEncoder is reloaded from the model name, not pickled")


def build_encoder(cfg: dict, name: str | None = None) -> BaseEncoder:
    name = name or cfg["preferred"]
    if name == "sentence_transformer":
        try:
            return SentenceTransformerEncoder(cfg["sentence_transformer_model"])
        except Exception as exc:  # model hub unreachable or package missing
            raise RuntimeError(f"Sentence Transformers model unavailable: {exc}") from exc
    if name == "glove_sif":
        return GloveSIFEncoder()
    if name == "lsa":
        c = cfg["lsa"]
        return LSAEncoder(c["dimensions"], c["random_state"], c["version"])
    raise ValueError(f"unknown encoder {name}")
