"""Build (or rebuild) the persistent index in RP_DATA_DIR (default ./var).

Usage: python scripts/build_index.py [--rebuild] [--encoder lsa|glove_sif]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from retrieval_platform.api.state import build_state  # noqa: E402
from retrieval_platform.common.config import settings  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true", help="delete the existing index first")
    ap.add_argument("--encoder", default=None)
    args = ap.parse_args()
    data_dir = Path(settings()["data_dir"])
    if args.rebuild and data_dir.exists():
        shutil.rmtree(data_dir)
    state = build_state(data_dir, args.encoder)
    print(json.dumps(state.im.stats(), indent=2))
    state.im.vectors.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
