"""Download and convert pinned pretrained word vectors used by the GloVe-SIF encoder.

Source: GloVe 6B 100d (Wikipedia 2014 + Gigaword 5), Stanford NLP, released under
the Public Domain Dedication and License (PDDL) v1.0, redistributed by gensim-data.
The download is verified against a pinned SHA-256 before conversion.

Usage: python scripts/download_models.py [--source path/to/glove-wiki-gigaword-100.gz]
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
URL = ("https://github.com/RaRe-Technologies/gensim-data/releases/download/"
       "glove-wiki-gigaword-100/glove-wiki-gigaword-100.gz")
SHA256 = "4934d4708bf3d65f28fc984dbbfa18af9cbd2505d166a7258a1a957808559b43"
VOCAB_LIMIT = 200_000  # words are frequency-ordered; keep the 200k most frequent
OUT_DIR = ROOT / "models" / "glove-100d-200k"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, help="pre-downloaded .gz file")
    args = ap.parse_args()
    src = args.source
    if src is None:
        src = ROOT / "models" / "downloads" / "glove-wiki-gigaword-100.gz"
        src.parent.mkdir(parents=True, exist_ok=True)
        if not src.exists():
            print(f"Downloading {URL}")
            urllib.request.urlretrieve(URL, src)
    digest = sha256_file(src)
    if digest != SHA256:
        print(f"Checksum mismatch: {digest}", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    words, vecs = [], []
    with gzip.open(src, "rt", encoding="utf-8") as fh:
        header = fh.readline().split()
        dim = int(header[1])
        for line in fh:
            parts = line.rstrip().split(" ")
            if len(parts) != dim + 1:
                continue
            words.append(parts[0])
            vecs.append(np.asarray(parts[1:], dtype=np.float32))
            if len(words) >= VOCAB_LIMIT:
                break
    np.save(OUT_DIR / "vectors.npy", np.vstack(vecs).astype(np.float16))
    (OUT_DIR / "vocab.txt").write_text("\n".join(words), encoding="utf-8")
    (OUT_DIR / "manifest.json").write_text(json.dumps({
        "model_id": "glove-wiki-gigaword-100@200k", "source_url": URL, "sha256": SHA256,
        "dimensions": dim, "vocab_size": len(words), "license": "PDDL-1.0",
    }, indent=2))
    print(f"Wrote {len(words)} vectors ({dim}d) to {OUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
