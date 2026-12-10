from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from retrieval_platform.common.schemas import EvidenceItem


class RetrieveRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(5, ge=1, le=50)
    filters: dict[str, str | list[str]] = Field(default_factory=dict)
    mode: Literal["semantic", "keyword", "hybrid"] = "hybrid"
    use_query_rewriting: bool = False
    use_reranking: bool = True


class RetrievalInfo(BaseModel):
    method: str
    reranked: bool
    query_variants: list[str]
    candidate_count: int
    index_version: str
    encoder: str


class RetrieveResponse(BaseModel):
    request_id: str
    query: str
    results: list[EvidenceItem]
    retrieval: RetrievalInfo
    latency_ms: dict[str, float]


class IngestRequest(BaseModel):
    source_path: str = Field(..., description="Path relative to the approved source directory")


class EvaluateRequest(BaseModel):
    configs: list[str] = Field(default_factory=lambda: ["hybrid_rrf", "hybrid+rerank"])
    split: Literal["dev", "test", "all"] = "test"
