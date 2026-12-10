"""Print index statistics, documents and (optionally) the chunks of one document.

Usage: python scripts/inspect_index.py [--document nx500-qos] [--query "packet loss"]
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
    ap.add_argument("--document")
    ap.add_argument("--query")
    args = ap.parse_args()
    st = build_state()
    im = st.im
    print(json.dumps(im.stats(), indent=2))
    for d in im.meta.list_documents("active"):
        n = sum(1 for c in im.active_chunks() if c.document_id == d["document_id"])
        print(f"{d['document_id']:18} v{d['version']:5} {d['updated_at'] or '':11} {n:3} chunks  {d['source_uri']}")
    if args.document:
        for c in im.active_chunks():
            if c.document_id == args.document:
                print(f"\n[{c.chunk_id}] page={c.page_number} section={' / '.join(c.section_path)}\n{c.text[:300]}")
    if args.query:
        r = st.svc.retrieve(args.query, 5, use_reranking=st.svc.reranker is not None)
        print(f"\n{r.method} {r.latency_ms['total']} ms")
        for e in r.results:
            print(f"{e.rank}. {e.chunk_id}  ({e.source_uri}, p.{e.page})")
    im.vectors.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
