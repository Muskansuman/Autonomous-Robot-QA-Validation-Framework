"""Markdown parser built on markdown-it-py. YAML front matter becomes metadata."""
from __future__ import annotations

import re
from pathlib import Path

import yaml
from markdown_it import MarkdownIt

from retrieval_platform.common.schemas import Block, ParsedDocument

_md = MarkdownIt("commonmark").enable("table")


def parse_markdown(path: str | Path) -> ParsedDocument:
    path = Path(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    metadata: dict = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if m:
        metadata = yaml.safe_load(m.group(1)) or {}
        text = text[m.end():]

    tokens = _md.parse(text)
    blocks: list[Block] = []
    i = 0
    in_list_item = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == "heading_open":
            blocks.append(Block(type="heading", text=tokens[i + 1].content.strip(), level=int(tok.tag[1])))
            i += 3
            continue
        if tok.type == "list_item_open":
            in_list_item += 1
        elif tok.type == "list_item_close":
            in_list_item -= 1
        elif tok.type == "inline" and tokens[i - 1].type == "paragraph_open":
            kind = "list_item" if in_list_item else "paragraph"
            blocks.append(Block(type=kind, text=tok.content.replace("\n", " ").strip()))
        elif tok.type in ("fence", "code_block"):
            blocks.append(Block(type="code", text=tok.content.rstrip("\n")))
        elif tok.type == "table_open":
            rows, row = [], []
            j = i + 1
            while tokens[j].type != "table_close":
                if tokens[j].type == "inline":
                    row.append(tokens[j].content)
                elif tokens[j].type == "tr_close":
                    rows.append(" | ".join(row)); row = []
                j += 1
            blocks.append(Block(type="table", text="\n".join(rows)))
            i = j
        i += 1
    if "title" not in metadata:
        first = next((b.text for b in blocks if b.type == "heading"), path.stem)
        metadata["title"] = first
    return ParsedDocument(source_uri=str(path), source_format="md", metadata=metadata, blocks=blocks)
