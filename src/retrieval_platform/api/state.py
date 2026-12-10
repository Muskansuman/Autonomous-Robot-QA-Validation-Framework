"""Application state: index manager, retrieval service, metrics, logger."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from retrieval_platform.common.config import PROJECT_ROOT, settings
from retrieval_platform.embeddings.encoder import BaseEncoder, build_encoder
from retrieval_platform.indexing.index_manager import IndexManager
from retrieval_platform.observability.logging import get_logger
from retrieval_platform.observability.metrics import Metrics
from retrieval_platform.retrieval.reranker import FeatureReranker
from retrieval_platform.retrieval.service import RetrievalService


@dataclass
class AppState:
    im: IndexManager
    svc: RetrievalService
    metrics: Metrics
    settings: dict
    client_scopes: dict[str, list[str]] | None  # api key -> allowed products (None = no ACL configured)

    @property
    def logger(self):
        return get_logger(level=self.settings["observability"]["log_level"])


def load_client_scopes() -> dict[str, list[str]] | None:
    raw = os.environ.get("RP_CLIENT_SCOPES")  # e.g. '{"key-a": ["nx500"], "key-b": ["nx300", "nx500"]}'
    return json.loads(raw) if raw else None


def build_state(data_dir: Path | None = None, encoder_name: str | None = None, persist: bool = True) -> AppState:
    s = settings()
    data_dir = Path(data_dir or s["data_dir"])
    encoder_name = encoder_name or os.environ.get("RP_ENCODER") or s["retrieval"]["embedding"]["preferred"]
    enc_path = data_dir / f"encoder-{encoder_name}.pkl"
    storage = data_dir if persist else None
    if persist and enc_path.exists() and (data_dir / "metadata.sqlite").exists():
        encoder = BaseEncoder.load(enc_path)
        im = IndexManager(encoder=encoder, settings=s, root=PROJECT_ROOT, storage_dir=storage)
    else:
        encoder = build_encoder(s["retrieval"]["embedding"], encoder_name)
        im = IndexManager(encoder=encoder, settings=s, root=PROJECT_ROOT, storage_dir=storage)
        im.build_from_directory(PROJECT_ROOT / s["ingestion"]["source_dir"])
        if persist:
            encoder.save(enc_path)
    rr_path = PROJECT_ROOT / s["retrieval"]["reranker"]["model_path"]
    reranker = None
    if rr_path.exists():
        rr = FeatureReranker.load(rr_path)
        if rr.meta.get("encoder") == im.encoder.model_id:
            reranker = rr  # only use a reranker trained against the same encoder
    svc = RetrievalService(im, s, reranker)
    return AppState(im=im, svc=svc, metrics=Metrics(s["observability"]["latency_histogram_buckets_ms"]),
                    settings=s, client_scopes=load_client_scopes())
