from pathlib import Path

from retrieval_platform.common.schemas import ParsedDocument
from retrieval_platform.ingestion.parsers.html_parser import parse_html
from retrieval_platform.ingestion.parsers.markdown_parser import parse_markdown
from retrieval_platform.ingestion.parsers.pdf_parser import parse_pdf

PARSERS = {".pdf": parse_pdf, ".html": parse_html, ".htm": parse_html, ".md": parse_markdown}


class UnsupportedFormatError(ValueError):
    pass


def parse_file(path: str | Path) -> ParsedDocument:
    path = Path(path)
    parser = PARSERS.get(path.suffix.lower())
    if parser is None:
        raise UnsupportedFormatError(f"Unsupported file type: {path.suffix}")
    return parser(path)
