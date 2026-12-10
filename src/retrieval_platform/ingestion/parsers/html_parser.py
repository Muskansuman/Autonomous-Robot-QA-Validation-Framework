"""HTML parser built on BeautifulSoup. Navigation, footer, script and style
elements are removed; headings, paragraphs, list items, code and tables are kept."""
from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup

from retrieval_platform.common.schemas import Block, ParsedDocument

BOILERPLATE = ["nav", "footer", "header", "script", "style", "noscript", "aside"]
CONTENT_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6", "p", "pre", "li", "table"]


def parse_html(path: str | Path) -> ParsedDocument:
    path = Path(path)
    soup = BeautifulSoup(path.read_text(encoding="utf-8", errors="replace"), "html.parser")
    metadata = {m.get("name"): m.get("content") for m in soup.find_all("meta") if m.get("name")}
    if soup.title and soup.title.string:
        metadata["title"] = soup.title.string.strip()
    for tag in soup.find_all(BOILERPLATE):
        tag.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup

    blocks: list[Block] = []
    for el in root.find_all(CONTENT_TAGS):
        # Skip elements nested in another captured element (e.g. <p> inside <li>, <code> in <pre>)
        if el.find_parent(["pre", "table", "li"]) is not None:
            continue
        name = el.name
        if name.startswith("h"):
            blocks.append(Block(type="heading", text=el.get_text(" ", strip=True), level=int(name[1])))
        elif name == "pre":
            blocks.append(Block(type="code", text=el.get_text().rstrip("\n")))
        elif name == "table":
            rows = [" | ".join(c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"]))
                    for tr in el.find_all("tr")]
            blocks.append(Block(type="table", text="\n".join(rows)))
        elif name == "li":
            blocks.append(Block(type="list_item", text=el.get_text(" ", strip=True)))
        else:
            text = el.get_text(" ", strip=True)
            if text:
                blocks.append(Block(type="paragraph", text=text))
    return ParsedDocument(source_uri=str(path), source_format="html", metadata=metadata, blocks=blocks)
