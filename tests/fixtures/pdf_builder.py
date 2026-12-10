"""Tiny PDF builders for tests. No network, no binary fixtures committed."""

from __future__ import annotations

from pathlib import Path


def write_pdf(path: str | Path, pages: list[list[str]], font_size: int = 10) -> Path:
    """Write one page per list of lines and return the path."""
    from fpdf import FPDF

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pdf = FPDF()
    pdf.set_auto_page_break(auto=False)
    for lines in pages:
        pdf.add_page()
        pdf.set_font("Helvetica", size=font_size)
        for line in lines:
            pdf.multi_cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    pdf.output(str(target))
    return target


def write_blank_pdf(path: str | Path) -> Path:
    """Write a PDF with one page and no text (text-less fixture)."""
    from fpdf import FPDF

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pdf = FPDF()
    pdf.add_page()
    pdf.output(str(target))
    return target


def write_encrypted_pdf(path: str | Path, source: str | Path, password: str = "secret") -> Path:
    """Encrypt an existing PDF with a user password."""
    from pypdf import PdfWriter

    target = Path(path)
    writer = PdfWriter(clone_from=str(source))
    writer.encrypt(password)
    with target.open("wb") as handle:
        writer.write(handle)
    return target


def write_text_file(path: str | Path, text: str) -> Path:
    """Write plain text, used for not-a-PDF fixtures."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target
