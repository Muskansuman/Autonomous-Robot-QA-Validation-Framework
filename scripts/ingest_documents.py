"""Ingest (add or update) documents into the persistent index.

Usage: python scripts/ingest_documents.py data/sample_docs/qos_guide.md [more files...]
       python scripts/ingest_documents.py --delete nx500-qos
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retrieval_platform.api.state import build_state  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--delete", action="append", default=[], metavar="DOCUMENT_ID")
    args = ap.parse_args()
    state = build_state()
    for f in args.files:
        r = state.im.ingest_file(f.resolve())
        print(json.dumps({k: r.get(k) for k in ("job_id", "document_id", "status", "action", "chunks", "error")}))
    for doc_id in args.delete:
        print(json.dumps(state.im.delete_document(doc_id)))
    state.im.vectors.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
