"""Tokenisation that keeps technical identifiers intact.

`NX-ALM-2041`, `ge-0/0/1`, `10.0.0.1`, `hello-interval` and `%OSPF-4-MTU_MISMATCH`
are kept as whole tokens *and* split into their parts, so an exact identifier
query matches strongly while partial queries ("alarm 2041", "hello interval")
still match.
"""
from __future__ import annotations

import re

_COMPOUND = re.compile(r"[a-z0-9]+(?:[-_./:%][a-z0-9]+)+|[a-z0-9]+")
_PARTS = re.compile(r"[a-z0-9]+")
# Code-like identifiers: alarm codes, syslog mnemonics, interface names, hex values
IDENTIFIER = re.compile(r"(?:%?[A-Z][A-Z0-9]*-\d-[A-Z_]+|[A-Z]{2,}-[A-Z]{2,}-\d{3,}|\b[a-z]{2}-\d+/\d+/\d+\b|0x[0-9a-fA-F]+)")

STOPWORDS = frozenset("""a an and are as at be by can do does for from how i if in into is it its my of on or
should that the their then there these this to was what when where which while who why will with you your
we our us me after before about than so not no use used using""".split())


def tokenize(text: str, keep_compounds: bool = True, drop_stopwords: bool = True) -> list[str]:
    text = text.lower()
    out: list[str] = []
    for m in _COMPOUND.finditer(text.replace("%", " %")):
        tok = m.group(0).strip("%")
        parts = _PARTS.findall(tok)
        if len(parts) > 1:
            if keep_compounds:
                out.append(tok)
            out.extend(parts)
        elif tok:
            out.append(tok)
    if drop_stopwords:
        out = [t for t in out if t not in STOPWORDS]
    return out


def word_tokens(text: str) -> list[str]:
    """Plain alphanumeric word tokens, used by the word-vector encoder."""
    return [t for t in _PARTS.findall(text.lower()) if t not in STOPWORDS]


def find_identifiers(text: str) -> list[str]:
    return [m.group(0) for m in IDENTIFIER.finditer(text)]
