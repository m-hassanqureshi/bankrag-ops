"""Section-aware token chunking with deterministic identifiers and lineage.

Structure is honoured first: numbered clauses and headings start a section,
tables stay whole, and only a section that exceeds the budget is split further,
on paragraphs, then sentences, then token windows. Token counts use the
embedding tokenizer (tiktoken cl100k_base).

Covers: ING-02, ING-06, ADR-0007.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from functools import lru_cache

import tiktoken

from app.errors import ChunkingError
from app.parser import Page, ParsedDocument

CHUNKER_VERSION = "ingest-chunker-v2"

_HEADING_NAMED = re.compile(
    r"^(?:article|section|schedule|annex|annexure|chapter|part)\s+[0-9ivxlc]+[.:)]?\s+\S",
    re.IGNORECASE,
)
_HEADING_NUMBERED = re.compile(r"^\d+(?:\.\d+)*[.)]?\s+[A-Z][^.]{0,90}$")
_HEADING_CAPS = re.compile(r"^[A-Z][A-Z0-9 ,&/'-]{3,70}$")
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")
_TABLE_PIPE = re.compile(r"\|")
_TABLE_NUMERIC = re.compile(r"\d")


@dataclass
class Chunk:
    """One chunk ready for embedding and payload construction."""

    chunk_id: str
    doc_id: str
    chunk_index: int
    text: str
    token_count: int
    content_hash: str
    page: int
    section: str | None
    bank: str
    doc_type: str
    title: str
    url: str
    effective_date: str | None
    classification: str = "public"
    parent_chunk_id: str | None = None
    prev_chunk_id: str | None = None
    next_chunk_id: str | None = None
    oversized: bool = False
    chunker_version: str = CHUNKER_VERSION

    def as_payload(
        self,
        *,
        embedding_version: str,
        parser_version: str,
        config_id: str,
        ingested_at: str,
    ) -> dict[str, object]:
        """Build the exact Qdrant payload for this chunk."""
        return {
            "doc_id": self.doc_id,
            "bank": self.bank,
            "doc_type": self.doc_type,
            "effective_date": self.effective_date,
            "page": self.page,
            "section": self.section,
            "content_hash": self.content_hash,
            "chunk_id": self.chunk_id,
            "chunk_index": self.chunk_index,
            "title": self.title,
            "url": self.url,
            "text": self.text,
            "token_count": self.token_count,
            "embedding_version": embedding_version,
            "parser_version": parser_version,
            "config_id": config_id,
            "parent_chunk_id": self.parent_chunk_id,
            "prev_chunk_id": self.prev_chunk_id,
            "next_chunk_id": self.next_chunk_id,
            "classification": self.classification,
            "ingested_at": ingested_at,
        }


@dataclass
class Block:
    """A structural unit before packing: heading, paragraph or table."""

    page: int
    section: str | None
    text: str
    kind: str = "paragraph"


@dataclass
class _Section:
    label: str | None
    blocks: list[Block] = field(default_factory=list)


@lru_cache(maxsize=1)
def _encoding() -> tiktoken.Encoding:
    return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    """Token count under the embedding tokenizer."""
    if not text:
        return 0
    return len(_encoding().encode(text))


def content_hash(text: str) -> str:
    """SHA-256 of the normalised chunk text, lowercase hex."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def is_heading(line: str) -> bool:
    """True when a line looks like a section heading or numbered clause title."""
    stripped = line.strip()
    if not stripped or len(stripped) > 100:
        return False
    if stripped.endswith(".") or stripped.endswith(",") or stripped.endswith(";"):
        return False
    if _HEADING_NAMED.match(stripped):
        return True
    if _HEADING_NUMBERED.match(stripped):
        return True
    if _HEADING_CAPS.match(stripped) and len(stripped.split()) >= 2:
        return True
    return False


def _looks_like_table_line(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    if len(_TABLE_PIPE.findall(stripped)) >= 2:
        return True
    digits = len(_TABLE_NUMERIC.findall(stripped))
    return digits >= 4 and len(stripped.split()) >= 3 and not stripped.endswith(".")


def _is_numbered_row(line: str) -> bool:
    """A numbered fee item such as '3) Accounts of Mustehiqeen of Zakat'."""
    return bool(re.match(r"^\d{1,3}[.)]\s+\S", line.strip()))


def _heading_blocks(section: _Section) -> bool:
    return bool(section.blocks) and all(block.kind == "heading" for block in section.blocks)


def _sections(pages: list[Page]) -> list[_Section]:
    """Group page lines into sections, paragraphs and table blocks."""
    sections: list[_Section] = [_Section(label=None)]
    paragraph: list[str] = []
    paragraph_page = pages[0].number if pages else 1
    table: list[str] = []
    table_page = paragraph_page

    def flush_paragraph() -> None:
        nonlocal paragraph
        text = "\n".join(line for line in paragraph if line.strip()).strip()
        if text:
            sections[-1].blocks.append(Block(paragraph_page, sections[-1].label, text))
        paragraph = []

    def flush_table() -> None:
        nonlocal table
        text = "\n".join(line for line in table if line.strip()).strip()
        if text:
            sections[-1].blocks.append(Block(table_page, sections[-1].label, text, kind="table"))
        table = []

    for page in pages:
        for line in page.text.split("\n"):
            stripped = line.strip()
            in_table_row = bool(table) and not _looks_like_table_line(stripped) and _is_numbered_row(stripped)
            if in_table_row:
                table.append(stripped)
                continue
            if table and not _looks_like_table_line(stripped):
                flush_table()
            if is_heading(stripped):
                flush_paragraph()
                flush_table()
                if sections and _heading_blocks(sections[-1]):
                    previous = sections[-1]
                    combined = f"{previous.label} {stripped}".strip()
                    previous.label = combined
                    previous.blocks = [
                        Block(page.number, combined, combined, kind="heading")
                    ]
                else:
                    sections.append(_Section(label=stripped, blocks=[]))
                    sections[-1].blocks.append(
                        Block(page.number, stripped, stripped, kind="heading")
                    )
                paragraph_page = page.number
                continue
            if _looks_like_table_line(stripped):
                flush_paragraph()
                if not table:
                    table_page = page.number
                table.append(stripped)
                continue
            if not stripped:
                flush_paragraph()
                paragraph_page = page.number
                continue
            if not paragraph:
                paragraph_page = page.number
            paragraph.append(stripped)
    flush_paragraph()
    flush_table()
    merged: list[_Section] = []
    pending: list[Block] = []
    for section in sections:
        if not section.blocks:
            continue
        if _heading_blocks(section):
            pending.extend(section.blocks)
            continue
        if pending:
            section.blocks.extend(pending)
            section.blocks.sort(key=lambda block: 0 if block.kind == "heading" else 1)
            pending = []
        merged.append(section)
    if pending and merged:
        merged[-1].blocks.extend(pending)
    return merged


def _split_sentences(text: str, chunk_size: int) -> list[str]:
    """Split a block into pieces no larger than chunk_size tokens."""
    if count_tokens(text) <= chunk_size:
        return [text]
    sentences = [part for part in _SENTENCE_BREAK.split(text) if part.strip()]
    pieces: list[str] = []
    buffer: list[str] = []
    buffer_tokens = 0
    for sentence in sentences:
        sentence_tokens = count_tokens(sentence)
        if sentence_tokens > chunk_size:
            if buffer:
                pieces.append(" ".join(buffer))
                buffer, buffer_tokens = [], 0
            pieces.extend(_token_windows(sentence, chunk_size))
            continue
        if buffer and buffer_tokens + sentence_tokens > chunk_size:
            pieces.append(" ".join(buffer))
            buffer, buffer_tokens = [], 0
        buffer.append(sentence)
        buffer_tokens += sentence_tokens
    if buffer:
        pieces.append(" ".join(buffer))
    return [piece for piece in pieces if piece.strip()]


def _token_windows(text: str, chunk_size: int) -> list[str]:
    tokens = _encoding().encode(text)
    windows = []
    for start in range(0, len(tokens), chunk_size):
        window = tokens[start : start + chunk_size]
        if window:
            windows.append(_encoding().decode(window).strip())
    return windows


def _tail_tokens(text: str, overlap_tokens: int) -> str:
    if overlap_tokens <= 0:
        return ""
    tokens = _encoding().encode(text)
    if len(tokens) <= overlap_tokens:
        return text
    return _encoding().decode(tokens[-overlap_tokens:]).strip()


def _split_table(text: str, chunk_size: int) -> list[str]:
    """Split an oversized table into row groups, repeating the header row."""
    lines = [line for line in text.split("\n") if line.strip()]
    if len(lines) <= 1:
        return _token_windows(text, chunk_size)
    header = lines[0] if "|" in lines[0] else ""
    rows = lines[1:] if header else lines
    pieces: list[str] = []
    buffer: list[str] = [header] if header else []
    buffer_tokens = count_tokens(header) if header else 0
    for row in rows:
        row_tokens = count_tokens(row)
        if row_tokens > chunk_size:
            if buffer and len(buffer) > (1 if header else 0):
                pieces.append("\n".join(buffer))
            buffer = [header] if header else []
            buffer_tokens = count_tokens(header) if header else 0
            pieces.extend(_token_windows(row, chunk_size))
            continue
        if buffer_tokens + row_tokens > chunk_size and len(buffer) > (1 if header else 0):
            pieces.append("\n".join(buffer))
            buffer = [header] if header else []
            buffer_tokens = count_tokens(header) if header else 0
        buffer.append(row)
        buffer_tokens += row_tokens
    if len(buffer) > (1 if header else 0):
        pieces.append("\n".join(buffer))
    return [piece for piece in pieces if piece.strip()] or [text]


def _pack_section(
    section: _Section,
    chunk_size: int,
    overlap_ratio: float,
) -> list[tuple[Block, list[Block]]]:
    """Pack one section into chunk groups: (first block, blocks)."""
    if not section.blocks:
        return []
    overlap_ratio = min(max(overlap_ratio, 0.0), 0.5)
    overlap_tokens = int(chunk_size * overlap_ratio)
    groups: list[tuple[Block, list[Block]]] = []
    buffer: list[Block] = []
    buffer_tokens = 0
    buffer_first: Block | None = None

    def flush() -> None:
        nonlocal buffer, buffer_tokens, buffer_first
        text = "\n\n".join(block.text for block in buffer).strip()
        if text and buffer_first is not None:
            groups.append((buffer_first, list(buffer)))
        buffer, buffer_tokens, buffer_first = [], 0, None

    def headings_only(blocks: list[Block]) -> bool:
        return all(block.kind == "heading" for block in blocks)

    for block in section.blocks:
        if block.kind == "table":
            table_pieces = (
                [block.text]
                if count_tokens(block.text) <= chunk_size
                else _split_table(block.text, chunk_size)
            )
            pieces = [Block(block.page, block.section, piece, block.kind) for piece in table_pieces]
        else:
            pieces = [
                Block(block.page, block.section, piece, block.kind)
                for piece in _split_sentences(block.text, chunk_size)
            ]
        for piece in pieces:
            piece_tokens = count_tokens(piece.text)
            if buffer and buffer_tokens + piece_tokens > chunk_size and not headings_only(buffer):
                previous_text = "\n\n".join(item.text for item in buffer)
                flush()
                if overlap_tokens:
                    seed = _tail_tokens(previous_text, overlap_tokens)
                    if seed and count_tokens(seed) + piece_tokens <= chunk_size:
                        buffer = [Block(piece.page, piece.section, seed, kind="overlap")]
                        buffer_tokens = count_tokens(seed)
                        buffer_first = buffer[0]
            if not buffer:
                buffer_first = piece
            if buffer and buffer_tokens + piece_tokens > chunk_size and not headings_only(buffer):
                flush()
                buffer_first = piece
            buffer.append(piece)
            buffer_tokens += piece_tokens
    flush()
    return groups


def chunk_document(
    doc_id: str,
    parsed: ParsedDocument,
    *,
    bank: str,
    doc_type: str,
    title: str,
    url: str,
    effective_date: str | None = None,
    chunk_size: int = 512,
    overlap_ratio: float = 0.1,
    min_chunk_size: int = 0,
    classification: str = "public",
) -> list[Chunk]:
    """Chunk a parsed document into deterministic, section-aware chunks."""
    if not doc_id:
        raise ChunkingError("doc_id is required")
    if chunk_size < 1:
        raise ChunkingError("chunk_size must be positive")
    sections = _sections(parsed.pages)
    if not sections:
        raise ChunkingError(f"no chunks produced for {doc_id}")

    draft: list[tuple[Block, str]] = []
    for section in sections:
        for first, blocks in _pack_section(section, chunk_size, overlap_ratio):
            text = "\n\n".join(block.text for block in blocks).strip()
            if text:
                draft.append((first, text))
    if not draft:
        raise ChunkingError(f"no chunks produced for {doc_id}")

    if min_chunk_size > 0:
        merged: list[tuple[Block, str]] = []
        for first, text in draft:
            if (
                merged
                and count_tokens(text) < min_chunk_size
                and merged[-1][0].section == first.section
                and count_tokens(merged[-1][1]) + count_tokens(text) <= chunk_size
            ):
                previous_first, previous_text = merged[-1]
                merged[-1] = (previous_first, f"{previous_text}\n\n{text}")
            else:
                merged.append((first, text))
        draft = merged
        forward: list[tuple[Block, str]] = []
        index = 0
        while index < len(draft):
            first, text = draft[index]
            tokens = count_tokens(text)
            if (
                tokens < min_chunk_size
                and index + 1 < len(draft)
                and tokens + count_tokens(draft[index + 1][1]) <= chunk_size
            ):
                next_first, next_text = draft[index + 1]
                forward.append((next_first, f"{text}\n\n{next_text}"))
                index += 2
                continue
            forward.append((first, text))
            index += 1
        draft = forward

    seen_hashes: set[str] = set()
    unique_draft: list[tuple[Block, str]] = []
    for first, text in draft:
        digest = content_hash(text)
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)
        unique_draft.append((first, text))
    draft = unique_draft

    chunks: list[Chunk] = []
    section_head: dict[str | None, str] = {}
    for index, (first, text) in enumerate(draft):
        chunk_id = f"{doc_id}-{index:04d}"
        section = first.section
        if section not in section_head:
            section_head[section] = chunk_id
        parent = None if section_head[section] == chunk_id else section_head[section]
        token_count = count_tokens(text)
        chunks.append(
            Chunk(
                chunk_id=chunk_id,
                doc_id=doc_id,
                chunk_index=index,
                text=text,
                token_count=token_count,
                content_hash=content_hash(text),
                page=first.page,
                section=section,
                bank=bank,
                doc_type=doc_type,
                title=title,
                url=url,
                effective_date=effective_date or parsed.effective_date,
                classification=classification,
                parent_chunk_id=parent,
                oversized=token_count > chunk_size,
            )
        )

    for position, chunk in enumerate(chunks):
        chunk.prev_chunk_id = chunks[position - 1].chunk_id if position > 0 else None
        chunk.next_chunk_id = (
            chunks[position + 1].chunk_id if position + 1 < len(chunks) else None
        )
    return chunks
