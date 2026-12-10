"""Configuration loading. YAML files in configs/ with environment overrides."""
from __future__ import annotations

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path

import yaml

PROJECT_ROOT = Path(os.environ.get("RP_PROJECT_ROOT", Path(__file__).resolve().parents[3]))
CONFIG_DIR = PROJECT_ROOT / "configs"


def load_yaml(name: str) -> dict:
    path = CONFIG_DIR / name
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@lru_cache(maxsize=1)
def settings() -> dict:
    cfg = {
        "ingestion": load_yaml("ingestion.yaml"),
        "chunking": load_yaml("chunking.yaml"),
        "retrieval": load_yaml("retrieval.yaml"),
        "evaluation": load_yaml("evaluation.yaml"),
        "observability": load_yaml("observability.yaml"),
    }
    cfg["data_dir"] = Path(os.environ.get("RP_DATA_DIR", PROJECT_ROOT / "var"))
    cfg["api_key"] = os.environ.get("RP_API_KEY")  # None => admin endpoints disabled
    return cfg


def config_fingerprint(obj: dict) -> str:
    """Stable short hash of a configuration, recorded with every index/eval run."""
    blob = json.dumps(obj, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:12]


def sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()
