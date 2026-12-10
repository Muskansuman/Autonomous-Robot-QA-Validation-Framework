"""Structured JSON logging. Raw queries are not logged by default; a salted hash and
the query length are logged instead so requests can be correlated without
retaining their content."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import time

_SALT = os.environ.get("RP_LOG_SALT", "rp-default-salt")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {"ts": round(time.time(), 3), "level": record.levelname, "logger": record.name,
                   "msg": record.getMessage()}
        extra = getattr(record, "fields", None)
        if extra:
            payload.update(extra)
        return json.dumps(payload, default=str)


def get_logger(name: str = "retrieval_platform", level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(JsonFormatter())
        logger.addHandler(h)
        logger.setLevel(level)
        logger.propagate = False
    return logger


def query_fingerprint(query: str) -> str:
    return hashlib.sha256((_SALT + query).encode()).hexdigest()[:16]


def redact_query(query: str, log_raw: bool) -> dict:
    return {"query": query} if log_raw else {"query_hash": query_fingerprint(query), "query_chars": len(query)}
