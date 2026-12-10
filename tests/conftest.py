import shutil
from pathlib import Path

import pytest

from retrieval_platform.common.config import PROJECT_ROOT, settings
from retrieval_platform.embeddings.encoder import build_encoder
from retrieval_platform.indexing.index_manager import IndexManager
from retrieval_platform.retrieval.reranker import FeatureReranker
from retrieval_platform.retrieval.service import RetrievalService

SAMPLE_DOCS = PROJECT_ROOT / "data" / "sample_docs"


@pytest.fixture(scope="session")
def cfg():
    return settings()


@pytest.fixture(scope="session")
def platform(cfg):
    """Read-only shared index over the sample corpus (LSA encoder, structure chunker)."""
    im = IndexManager(encoder=build_encoder(cfg["retrieval"]["embedding"], "lsa"), settings=cfg, root=PROJECT_ROOT)
    im.build_from_directory(SAMPLE_DOCS)
    rr_path = PROJECT_ROOT / cfg["retrieval"]["reranker"]["model_path"]
    rr = FeatureReranker.load(rr_path) if rr_path.exists() else None
    return im, RetrievalService(im, cfg, rr)


@pytest.fixture()
def corpus_copy(tmp_path) -> Path:
    """Writable copy of the corpus for tests that change documents."""
    dst = tmp_path / "data" / "sample_docs"
    shutil.copytree(SAMPLE_DOCS, dst)
    return tmp_path
