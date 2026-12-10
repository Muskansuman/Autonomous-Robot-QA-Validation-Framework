"""PDF parser built on PyMuPDF.

Headings are inferred from font size and weight: the most common font size is
treated as body text, and larger bold sizes are mapped to heading levels in
descending order. Monospace fonts are treated as code. Page numbers are kept on
every block so evidence can cite a page.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pymupdf

from retrieval_platform.common.schemas import Block, ParsedDocument

MONO_HINTS = ("courier", "mono", "consolas")


def _block_style(block: dict) -> tuple[float, bool, bool, str]:
    spans = [s for line in block.get("lines", []) for s in line.get("spans", []) if s["text"].strip()]
    if not spans:
        return 0.0, False, False, ""
    size = Counter(round(s["size"], 1) for s in spans).most_common(1)[0][0]
    bold = all("bold" in s["font"].lower() or (s["flags"] & 16) for s in spans)
    mono = all(any(h in s["font"].lower() for h in MONO_HINTS) for s in spans)
    if mono:
        text = "\n".join("".join(s["text"] for s in line["spans"]) for line in block["lines"])
    else:
        text = " ".join("".join(s["text"] for s in line["spans"]).strip() for line in block["lines"])
    return size, bold, mono, text


def parse_pdf(path: str | Path) -> ParsedDocument:
    path = Path(path)
    doc = pymupdf.open(path)
    raw: list[tuple[int, float, bool, bool, str]] = []
    size_counter: Counter = Counter()
    for page_index, page in enumerate(doc, start=1):
        for block in page.get_text("dict")["blocks"]:
            if block.get("type") != 0:
                continue  # images are not extracted in v1
            size, bold, mono, text = _block_style(block)
            if not text.strip():
                continue
            raw.append((page_index, size, bold, mono, text))
            if not bold and not mono:
                size_counter[size] += len(text)

    body_size = size_counter.most_common(1)[0][0] if size_counter else 10.0
    heading_sizes = sorted({s for _, s, b, m, _ in raw if b and not m and s >= body_size * 1.1}, reverse=True)
    level_of = {s: i + 1 for i, s in enumerate(heading_sizes)}

    blocks: list[Block] = []
    for page_index, size, bold, mono, text in raw:
        if mono:
            blocks.append(Block(type="code", text=text, page=page_index))
        elif bold and size in level_of:
            blocks.append(Block(type="heading", text=text.strip(), level=level_of[size], page=page_index))
        else:
            blocks.append(Block(type="paragraph", text=text.strip(), page=page_index))

    metadata: dict = {}
    subject = (doc.metadata or {}).get("subject") or ""
    try:
        metadata.update(json.loads(subject))
    except (json.JSONDecodeError, TypeError):
        pass
    if not metadata.get("title"):
        metadata["title"] = (doc.metadata or {}).get("title") or path.stem
    metadata["page_count"] = doc.page_count
    doc.close()
    return ParsedDocument(source_uri=str(path), source_format="pdf", metadata=metadata, blocks=blocks)
