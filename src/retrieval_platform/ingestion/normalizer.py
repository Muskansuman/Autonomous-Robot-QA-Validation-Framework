"""Text normalisation that preserves technical tokens.

We deliberately avoid NFKC (it rewrites characters such as superscripts and
full-width forms that can matter in identifiers) and never touch code blocks
beyond trimming trailing whitespace.
"""
from __future__ import annotations

import re
import unicodedata

from retrieval_platform.common.schemas import Block, ParsedDocument

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍﻿"), None)
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                         "–": "-", "—": " - ", " ": " ", "−": "-"})
# "hot- swappable" (PDF line-break hyphenation) -> "hot-swappable"; requires a lowercase
# continuation so that identifiers and ranges are left untouched.
_BROKEN_HYPHEN = re.compile(r"(?<=[a-z])- (?=[a-z])")
_WS = re.compile(r"[ \t\r\f\v]+")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_ZERO_WIDTH).translate(_QUOTES)
    text = _WS.sub(" ", text.replace("\n", " "))
    text = _BROKEN_HYPHEN.sub("-", text)
    return text.strip()


def normalize_code(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(_ZERO_WIDTH)
    return "\n".join(line.rstrip() for line in text.splitlines()).strip("\n")


def normalize_document(doc: ParsedDocument) -> ParsedDocument:
    blocks: list[Block] = []
    for b in doc.blocks:
        if b.type in ("code", "table"):
            text = normalize_code(b.text)
        else:
            text = normalize_text(b.text)
        if text:
            blocks.append(b.model_copy(update={"text": text}))
    return doc.model_copy(update={"blocks": blocks})
