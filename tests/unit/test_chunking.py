"""Chunking behaviour: determinism, lineage, budget, tables, sections.

Covers: ING-02, ING-06, ADR-0007.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from runtime import claim_app_package, release_app_package  # noqa: E402

claim_app_package()

from app.chunker import (  # noqa: E402
    _tail_tokens,
    chunk_document,
    content_hash,
    count_tokens,
)
from app.errors import ChunkingError  # noqa: E402
from app.parser import Page, ParsedDocument  # noqa: E402

release_app_package()


def _document(pages: list[str], effective_date: str | None = "2025-01-01") -> ParsedDocument:
    parsed_pages = [Page(number=index, text=text) for index, text in enumerate(pages, start=1)]
    return ParsedDocument(
        pages=parsed_pages,
        text="\n\n".join(pages),
        effective_date=effective_date,
    )


def _chunk(parsed: ParsedDocument, **overrides):
    options = {
        "bank": "hbl",
        "doc_type": "terms",
        "title": "Consumer Terms",
        "url": "https://example.test/terms.pdf",
        "chunk_size": 512,
        "overlap_ratio": 0.1,
    }
    options.update(overrides)
    return chunk_document("doc-1", parsed, **options)


def test_chunk_ids_are_deterministic_zero_padded_and_indexed():
    parsed = _document(["1. First clause", "Paragraph one is short.", "2. Second clause", "Paragraph two is also short."])
    first = _chunk(parsed, chunk_size=40, overlap_ratio=0.0)
    second = _chunk(parsed, chunk_size=40, overlap_ratio=0.0)
    assert [chunk.chunk_id for chunk in first] == [chunk.chunk_id for chunk in second]
    assert first[0].chunk_id == "doc-1-0000"
    assert first[1].chunk_id == "doc-1-0001"
    assert [chunk.chunk_index for chunk in first] == [0, 1]


def test_content_hash_is_sha256_of_chunk_text():
    chunks = _chunk(_document(["Account terms body."]))
    for chunk in chunks:
        expected = hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()
        assert chunk.content_hash == expected == content_hash(chunk.text)
        assert chunk.token_count == count_tokens(chunk.text)


def test_lineage_pointers_link_neighbours_and_section_head():
    pages = [
        "1. Fees",
        "The monthly fee is charged on the first day of each month. " * 3,
        "The closure fee is charged once per account closure event. " * 3,
        "2. Charges",
        "Charge text is short.",
    ]
    chunks = _chunk(_document(pages), chunk_size=30, overlap_ratio=0.0)
    assert len(chunks) >= 3
    assert chunks[0].prev_chunk_id is None
    assert chunks[0].next_chunk_id == chunks[1].chunk_id
    assert chunks[1].prev_chunk_id == chunks[0].chunk_id
    assert chunks[-1].next_chunk_id is None
    assert chunks[0].parent_chunk_id is None
    assert chunks[1].parent_chunk_id == chunks[0].chunk_id


def test_chunks_respect_the_token_budget():
    long_text = "The bank may revise the fee schedule after notice. " * 40
    chunks = _chunk(_document([long_text]), chunk_size=48, overlap_ratio=0.1)
    assert len(chunks) > 1
    assert all(chunk.token_count <= 48 for chunk in chunks)


def test_overlap_repeats_the_tail_of_the_previous_chunk():
    paragraphs = ["alpha " * 20, "beta " * 20, "gamma " * 20, "delta " * 20]
    page = "\n\n".join(paragraphs)
    chunks = _chunk(_document([page]), chunk_size=45, overlap_ratio=0.5)
    assert len(chunks) >= 2
    seed = _tail_tokens(chunks[0].text, int(45 * 0.5))
    assert seed
    assert chunks[1].text.startswith(seed)


def test_oversized_tables_split_by_row_and_preserve_every_row():
    table = "\n".join(
        f"| Fee {row} | PKR {row}00 | per transaction |" for row in range(1, 12)
    )
    chunks = _chunk(
        _document(["Schedule of charges", table]),
        chunk_size=30,
        overlap_ratio=0.0,
    )
    table_chunks = [chunk for chunk in chunks if "| Fee" in chunk.text]
    assert len(table_chunks) > 1
    joined = "\n".join(chunk.text for chunk in table_chunks)
    for row in range(1, 12):
        assert f"| Fee {row} |" in joined
    assert all(chunk.token_count <= 30 for chunk in table_chunks)


def test_small_table_stays_whole():
    table = "\n".join(f"| Fee {row} | PKR {row}00 | per transaction |" for row in range(1, 4))
    chunks = _chunk(
        _document(["Schedule of charges", table]),
        chunk_size=200,
        overlap_ratio=0.0,
    )
    table_chunks = [chunk for chunk in chunks if "| Fee" in chunk.text]
    assert len(table_chunks) == 1
    for row in range(1, 4):
        assert f"| Fee {row} |" in table_chunks[0].text


def test_section_labels_are_attached_to_chunks():
    pages = [
        "1. Fees and charges",
        "The bank charges a monthly fee. " * 5,
        "2. Account closure",
        "Closure is free of charge. " * 5,
    ]
    chunks = _chunk(_document(pages), chunk_size=60, overlap_ratio=0.0)
    sections = {chunk.section for chunk in chunks}
    assert "1. Fees and charges" in sections
    assert "2. Account closure" in sections


def test_payload_matches_contract_shape():
    chunk = _chunk(_document(["Single short paragraph."]))[0]
    payload = chunk.as_payload(
        embedding_version="bge-small-en-v1.5@test",
        parser_version="ingest-parser-v1",
        config_id="ingest-default-v1",
        ingested_at="2025-01-01T00:00:00+00:00",
    )
    required = {
        "doc_id",
        "bank",
        "doc_type",
        "effective_date",
        "page",
        "section",
        "content_hash",
        "chunk_id",
        "chunk_index",
        "title",
        "url",
        "text",
        "token_count",
        "embedding_version",
        "parser_version",
        "config_id",
        "parent_chunk_id",
        "prev_chunk_id",
        "next_chunk_id",
        "classification",
        "ingested_at",
    }
    assert set(payload) == required
    assert payload["effective_date"] == "2025-01-01"


def test_missing_doc_id_is_rejected():
    with pytest.raises(ChunkingError):
        chunk_document(
            "",
            _document(["text"]),
            bank="hbl",
            doc_type="terms",
            title="t",
            url="https://example.test",
        )


def test_numbered_table_rows_stay_in_the_table():
    rows = [
        "| 1 | Financing of import bills | Rs. 500 |",
        "| 2 | Issuance of proceeds realization | Rs. 200 |",
        "3) Accounts of Mustehiqeen of Zakat",
        "4) Standing instruction charges in",
    ]
    page = "SCHEDULE OF BANK CHARGES\n" + "\n".join(rows)
    chunks = _chunk(_document([page]), chunk_size=200, overlap_ratio=0.0, min_chunk_size=0)
    assert len(chunks) == 1
    for row in rows:
        assert row in chunks[0].text


def test_consecutive_heading_lines_merge_into_one_section():
    page = "BRANCHLESS BANKING TERMS AND\nCONDITIONS - LEVEL 0, 1\n\nThe account holder must keep the PIN secret."
    chunks = _chunk(_document([page]), chunk_size=200, overlap_ratio=0.0)
    assert len(chunks) == 1
    assert "BRANCHLESS BANKING TERMS AND CONDITIONS - LEVEL 0, 1" in chunks[0].text
    assert "PIN secret" in chunks[0].text


def test_heading_only_sections_do_not_emit_tiny_chunks():
    page = "1. Fees\n\n2. Charges\n\nThe annual fee is Rs. 500."
    chunks = _chunk(_document([page]), chunk_size=200, overlap_ratio=0.0)
    assert len(chunks) == 1
    assert "annual fee is Rs. 500" in chunks[0].text


def test_duplicate_chunks_are_dropped():
    page = "The bank charges a monthly fee of Rs. 100 for this service.\n\n" * 3
    chunks = _chunk(_document([page]), chunk_size=200, overlap_ratio=0.0, min_chunk_size=0)
    assert len(chunks) == 1


def test_small_chunks_merge_up_to_the_budget():
    page = "Short intro line.\n\nAnother short sentence here.\n\nThird short sentence here."
    chunks = _chunk(_document([page]), chunk_size=100, overlap_ratio=0.0, min_chunk_size=20)
    assert len(chunks) == 1
    assert chunks[0].token_count <= 100
