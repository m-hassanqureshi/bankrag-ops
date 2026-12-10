"""Parser behaviour: page numbers, cleaning, margin stripping, invalid input.

Covers: ING-01.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

from pdf_builder import write_blank_pdf, write_encrypted_pdf, write_pdf, write_text_file  # noqa: E402
from runtime import claim_app_package, release_app_package  # noqa: E402

claim_app_package()

from app.errors import InvalidDocument, UnparseableDocument  # noqa: E402
from app.parser import PARSER_VERSION, parse_pdf, printable_ascii_ratio  # noqa: E402

release_app_package()


def test_parses_pages_with_one_based_numbers(tmp_path):
    pdf = write_pdf(
        tmp_path / "two-pages.pdf",
        [["First page opens the terms"], ["Second page closes the terms"]],
    )
    parsed = parse_pdf(pdf)
    assert parsed.page_count == 2
    assert [page.number for page in parsed.pages] == [1, 2]
    assert "First page opens the terms" in parsed.pages[0].text
    assert "Second page closes the terms" in parsed.pages[1].text
    assert parsed.parser_version == PARSER_VERSION


def test_collapses_whitespace_and_joins_hyphenated_lines(tmp_path):
    pdf = write_pdf(
        tmp_path / "hyphen.pdf",
        [["Account   maintenance fee is inter-", "national and fixed", "Fee   schedule"]],
    )
    parsed = parse_pdf(pdf)
    assert "international" in parsed.text
    assert "Account maintenance fee" in parsed.text
    assert "  " not in parsed.text


def test_strips_repeated_header_and_footer_lines(tmp_path):
    pages = [
        ["ACME BANK LIMITED", "Consumer Terms", "Section one text body", "Page 1 of 3"],
        ["ACME BANK LIMITED", "Consumer Terms", "Section two different body", "Page 2 of 3"],
        ["ACME BANK LIMITED", "Consumer Terms", "Section three other body", "Page 3 of 3"],
    ]
    parsed = parse_pdf(write_pdf(tmp_path / "headers.pdf", pages))
    assert "ACME BANK LIMITED" not in parsed.text
    assert "Section one text body" in parsed.text
    assert "Section three other body" in parsed.text


def test_zero_byte_file_is_invalid(tmp_path):
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    with pytest.raises(InvalidDocument):
        parse_pdf(empty)


def test_non_pdf_bytes_are_invalid(tmp_path):
    target = write_text_file(tmp_path / "notes.pdf", "this is not a pdf")
    with pytest.raises(InvalidDocument):
        parse_pdf(target)


def test_encrypted_pdf_is_unparseable(tmp_path):
    source = write_pdf(tmp_path / "source.pdf", [["Sensitive terms text"]])
    encrypted = write_encrypted_pdf(tmp_path / "locked.pdf", source)
    with pytest.raises(UnparseableDocument):
        parse_pdf(encrypted)


def test_textless_pdf_is_unparseable(tmp_path):
    blank = write_blank_pdf(tmp_path / "blank.pdf")
    with pytest.raises(UnparseableDocument):
        parse_pdf(blank)


def test_extracts_effective_date_when_stated(tmp_path):
    pdf = write_pdf(
        tmp_path / "dated.pdf",
        [["These terms are effective from 01 January 2025 until further notice."]],
    )
    parsed = parse_pdf(pdf)
    assert parsed.effective_date == "2025-01-01"


def test_printable_ratio_separates_prose_from_broken_glyphs():
    prose = "The bank shall charge a fee for duplicate statements on request. "
    broken = "\u00fe\u00ff" * 60
    assert printable_ascii_ratio(prose) > 0.95
    assert printable_ascii_ratio(broken) < 0.6
    assert printable_ascii_ratio("") == 0.0
