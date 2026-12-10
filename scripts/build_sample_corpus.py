"""Render the authored corpus sources (data/corpus_src/*.md) into the sample
corpus (data/sample_docs/) as PDF, HTML or Markdown, so that all three parsers
are exercised. Also derives version 2.0 of the troubleshooting guide.

Usage: python scripts/build_sample_corpus.py
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import markdown as md_lib
import yaml
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, Preformatted, SimpleDocTemplate, Spacer, ListFlowable, ListItem

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "corpus_src"
OUT = ROOT / "data" / "sample_docs"


def split_front_matter(text: str) -> tuple[dict, str]:
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        return {}, text
    return yaml.safe_load(m.group(1)), m.group(2)


def derive_tsg_v2(meta: dict, body: str) -> tuple[dict, str]:
    """Version 2.0 renames counter commands and adds two sections."""
    meta = dict(meta)
    meta.update(document_id="nx500-tsg-v2.0", version="2.0",
                published_at="2026-03-01", updated_at="2026-03-15")
    body = body.replace("show interface counters errors", "show interfaces statistics errors")
    body = body.replace("show interface brief", "show interfaces terse")
    extra = """
### Microbursts

Microbursts are traffic bursts that last a few milliseconds and overflow an egress buffer even though the average utilisation reported over five minutes looks low. They cause output drops and short loss events that are invisible to SNMP polling. Enable streaming telemetry with a 10 second sample interval, or use `show interfaces statistics buffer-peak` (new in release 2.0) to display the peak buffer occupancy since the counters were last cleared.
"""
    body = body.replace("## Latency and Jitter", extra.strip() + "\n\n## Latency and Jitter")
    return meta, body


# ---------------------------------------------------------------- renderers
def render_md(meta: dict, body: str, path: Path) -> None:
    fm = {k: v for k, v in meta.items() if k != "target_format"}
    path.write_text("---\n" + yaml.safe_dump(fm, sort_keys=False) + "---\n" + body, encoding="utf-8")


def render_html(meta: dict, body: str, path: Path) -> None:
    html_body = md_lib.markdown(body, extensions=["fenced_code", "tables"])
    metas = "\n".join(
        f'    <meta name="{k}" content="{v}">' for k, v in meta.items() if k not in ("target_format", "title")
    )
    path.write_text(
        f"<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n    <meta charset=\"utf-8\">\n"
        f"    <title>{meta['title']}</title>\n{metas}\n</head>\n<body>\n<nav>Docs home | Search</nav>\n"
        f"<main>\n{html_body}\n</main>\n<footer>Sample corpus - CC0</footer>\n</body>\n</html>\n",
        encoding="utf-8",
    )


def _inline(text: str) -> str:
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"`([^`]+)`", r'<font face="Courier">\1</font>', text)


def render_pdf(meta: dict, body: str, path: Path) -> None:
    styles = {
        1: ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=18, leading=22, spaceAfter=8),
        2: ParagraphStyle("h2", fontName="Helvetica-Bold", fontSize=14, leading=18, spaceBefore=10, spaceAfter=6),
        3: ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=12, leading=15, spaceBefore=6, spaceAfter=4),
    }
    body_style = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=13, spaceAfter=6)
    code_style = ParagraphStyle("code", fontName="Courier", fontSize=8.5, leading=10.5, leftIndent=8, spaceAfter=6)
    story, para, in_code, code, items = [], [], False, [], []

    def flush_para():
        if para:
            story.append(Paragraph(_inline(" ".join(para)), body_style))
            para.clear()

    def flush_items():
        if items:
            story.append(ListFlowable([ListItem(Paragraph(_inline(i), body_style)) for i in items],
                                      bulletType="1"))
            items.clear()

    for line in body.splitlines():
        if line.startswith("```"):
            if in_code:
                story.append(Preformatted("\n".join(code), code_style))
                code.clear()
            else:
                flush_para(); flush_items()
            in_code = not in_code
            continue
        if in_code:
            code.append(line)
            continue
        h = re.match(r"^(#{1,3}) (.*)$", line)
        if h:
            flush_para(); flush_items()
            story.append(Paragraph(_inline(h.group(2)), styles[len(h.group(1))]))
        elif re.match(r"^\d+\. ", line):
            flush_para()
            items.append(re.sub(r"^\d+\. ", "", line))
        elif not line.strip():
            flush_para(); flush_items()
        else:
            para.append(line.strip())
    flush_para(); flush_items()

    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            title=meta["title"], author="Sample corpus (CC0)",
                            subject=json.dumps({k: v for k, v in meta.items() if k != "target_format"}),
                            keywords=meta.get("product", ""))
    doc.build(story)


RENDERERS = {"md": (render_md, ".md"), "html": (render_html, ".html"), "pdf": (render_pdf, ".pdf")}


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    count = 0
    for src in sorted(SRC.glob("*.md")):
        meta, body = split_front_matter(src.read_text(encoding="utf-8"))
        variants = [(meta, body, src.stem)]
        if meta["document_id"] == "nx500-tsg-v1.2":
            variants = [(meta, body, src.stem + "_v1.2")]
            m2, b2 = derive_tsg_v2(meta, body)
            variants.append((m2, b2, src.stem + "_v2.0"))
        for m, b, stem in variants:
            fn, ext = RENDERERS[m["target_format"]]
            fn(m, b, OUT / f"{stem}{ext}")
            count += 1
    print(f"Rendered {count} documents into {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
