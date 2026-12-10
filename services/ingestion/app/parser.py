"""PDF text extraction and normalisation for bank policy documents.

The parser keeps 1-based page numbers, removes repeated headers and footers by
frequency, dehyphenates wrapped words and collapses whitespace. The rules are
versioned so a chunk can always be traced back to the text that produced it.

Covers: ING-01, ING-02.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

from app.errors import InvalidDocument, UnparseableDocument

PARSER_VERSION = "ingest-parser-v1"
MIN_PRINTABLE_RATIO = float(os.environ.get("INGESTION_MIN_PRINTABLE_RATIO", "0.6"))


def printable_ascii_ratio(text: str) -> float:
    """Share of characters that are printable ASCII or common whitespace.

    A PDF whose font mapping is broken yields replacement glyphs rather than English words, so the
    ratio falls far below normal prose. The cutoff is a configurable heuristic and needs calibration
    against more documents; it is not a benchmark.
    """
    if not text:
        return 0.0
    good = sum(1 for char in text if 0x20 <= ord(char) <= 0x7E or char in "\n\r\t")
    return good / len(text)

_PAGE_NUMBER = re.compile(r"^\s*(?:page\s+)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?\s*$", re.IGNORECASE)
_MULTI_SPACE = re.compile(r"[ \t\u00a0]{2,}")
_MULTI_NEWLINE = re.compile(r"\n{3,}")
_HYPHEN_BREAK = re.compile(r"(?<=\w)-\n(?=\w)")
_SOFT_HYPHEN = re.compile(r"[\u00ad\u200b\ufeff]")
_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}
_MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
)
_DATE_TEXT = re.compile(rf"\b(\d{{1,2}})\s+({_MONTHS})\s+(\d{{4}})\b", re.IGNORECASE)
_DATE_ISO = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_EFFECTIVE_MARKER = re.compile(r"effective|w\.e\.f|with effect from", re.IGNORECASE)


@dataclass
class Page:
    """One parsed page with its 1-based source number."""

    number: int
    text: str


@dataclass
class ParsedDocument:
    """Cleaned document text plus per-page segments and metadata."""

    pages: list[Page]
    text: str
    parser_version: str = PARSER_VERSION
    effective_date: str | None = None
    page_count: int = 0
    metadata: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.page_count:
            self.page_count = len(self.pages)


def _normalise_characters(text: str) -> str:
    for source, target in _LIGATURES.items():
        text = text.replace(source, target)
    text = _SOFT_HYPHEN.sub("", text)
    text = unicodedata.normalize("NFKC", text)
    return text.replace("\r\n", "\n").replace("\r", "\n")


def clean_text(text: str) -> str:
    """Collapse whitespace, dehyphenate wrapped words and strip soft hyphens."""
    text = _normalise_characters(text)
    text = _HYPHEN_BREAK.sub("", text)
    text = _MULTI_SPACE.sub(" ", text)
    text = _MULTI_NEWLINE.sub("\n\n", text)
    lines = [line.strip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def _header_footer_keys(pages: list[str]) -> set[str]:
    """Find short lines repeated on most pages in the top or bottom margin."""
    if len(pages) < 2:
        return set()
    threshold = max(2, int(len(pages) * 0.6 + 0.999))
    counts: dict[str, int] = {}
    for page in pages:
        lines = [line.strip() for line in page.split("\n") if line.strip()]
        edges = set(lines[:3]) | set(lines[-3:])
        for line in edges:
            if len(line) <= 120:
                counts[line] = counts.get(line, 0) + 1
    repeated = {line for line, count in counts.items() if count >= threshold}
    return repeated


def _strip_margin_lines(text: str, repeated: set[str]) -> str:
    kept: list[str] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped and (stripped in repeated or _PAGE_NUMBER.match(stripped)):
            continue
        kept.append(line)
    return "\n".join(kept)


def _extract_effective_date(text: str) -> str | None:
    """Return an ISO date near an effective marker, else the first ISO date."""
    head = text[:4000]
    for match in _EFFECTIVE_MARKER.finditer(head):
        window = head[match.start() : match.start() + 240]
        iso = _DATE_ISO.search(window)
        if iso:
            return iso.group(1)
        textual = _DATE_TEXT.search(window)
        if textual:
            day, month, year = textual.groups()
            try:
                from datetime import date

                parsed = date(
                    int(year),
                    [
                        "january",
                        "february",
                        "march",
                        "april",
                        "may",
                        "june",
                        "july",
                        "august",
                        "september",
                        "october",
                        "november",
                        "december",
                    ].index(month.lower())
                    + 1,
                    int(day),
                )
            except ValueError:
                continue
            return parsed.isoformat()
    iso = _DATE_ISO.search(head)
    return iso.group(1) if iso else None


def parse_pdf(path: str | Path) -> ParsedDocument:
    """Parse a PDF from disk. Raises InvalidDocument or UnparseableDocument."""
    file_path = Path(path)
    try:
        size = file_path.stat().st_size
    except OSError as exc:
        raise InvalidDocument(f"file not readable: {file_path.name}") from exc
    if size == 0:
        raise InvalidDocument(f"file is empty: {file_path.name}")
    with file_path.open("rb") as handle:
        data = handle.read()
    return parse_pdf_bytes(data, source_name=file_path.name)


def parse_pdf_bytes(data: bytes, source_name: str = "document.pdf") -> ParsedDocument:
    """Parse PDF bytes. Raises InvalidDocument or UnparseableDocument."""
    if not data:
        raise InvalidDocument(f"file is empty: {source_name}")
    if not data.lstrip()[:5].startswith(b"%PDF") and b"%PDF" not in data[:1024]:
        raise InvalidDocument(f"not a PDF file: {source_name}")
    import io

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:  # pypdf raises several classes for bad input
        raise UnparseableDocument(f"pdf could not be opened: {source_name}") from exc
    if getattr(reader, "is_encrypted", False):
        try:
            decrypted = reader.decrypt("")
        except Exception as exc:
            raise UnparseableDocument(f"encrypted pdf: {source_name}") from exc
        if not decrypted:
            raise UnparseableDocument(f"encrypted pdf: {source_name}")
    try:
        raw_pages = [page.extract_text() or "" for page in reader.pages]
    except Exception as exc:
        raise UnparseableDocument(f"pdf text extraction failed: {source_name}") from exc

    normalised = [_normalise_characters(page) for page in raw_pages]
    repeated = _header_footer_keys(normalised)

    pages: list[Page] = []
    for index, raw in enumerate(normalised, start=1):
        text = clean_text(_strip_margin_lines(raw, repeated))
        pages.append(Page(number=index, text=text))

    full_text = clean_text("\n\n".join(page.text for page in pages if page.text))
    if not full_text:
        raise UnparseableDocument(f"no extractable text: {source_name}")

    ratio = printable_ascii_ratio(full_text)
    if ratio < MIN_PRINTABLE_RATIO:
        raise UnparseableDocument(
            f"text layer is not machine readable: {source_name} "
            f"printable_ascii_ratio={ratio:.3f} below {MIN_PRINTABLE_RATIO}"
        )

    metadata: dict[str, str] = {}
    try:
        raw_meta = reader.metadata or {}
        for key in ("/Title", "/Author", "/Producer"):
            value = raw_meta.get(key) if hasattr(raw_meta, "get") else None
            if value:
                metadata[key.lstrip("/").lower()] = str(value)
    except Exception:
        metadata = {}

    return ParsedDocument(
        pages=pages,
        text=full_text,
        parser_version=PARSER_VERSION,
        effective_date=_extract_effective_date(full_text),
        page_count=len(pages),
        metadata=metadata,
    )
