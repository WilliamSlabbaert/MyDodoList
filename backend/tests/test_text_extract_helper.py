"""TextExtractHelper: PDF, Word and Markdown to text. No database needed. Run from backend/: python -m pytest."""
import io

import docx
import pytest

from app.helpers.text_extract_helper import ExtractedPage, TextExtractHelper, TextExtractionError


def _pdf(*pages: str) -> bytes:
    """A minimal valid PDF with one line of text per page (Helvetica), built by hand so tests need no files."""
    page_ids = [4 + 2 * i for i in range(len(pages))]  # each page is followed by its content stream
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{' '.join(f'{i} 0 R' for i in page_ids)}] /Count {len(pages)} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for page_id, text in zip(page_ids, pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {page_id + 1} 0 R >>"
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


def _docx() -> bytes:
    document = docx.Document()
    document.add_heading("Trip plan", level=0)  # level 0 = the "Title" style
    document.add_heading("Flights", level=2)
    document.add_paragraph("Depart 09:30 from gate D4.")
    document.add_paragraph("Passport", style="List Bullet")
    table = document.add_table(rows=2, cols=2)
    for (row, col), text in {(0, 0): "Day", (0, 1): "City", (1, 0): "Mon", (1, 1): "Lyon"}.items():
        table.cell(row, col).text = text
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_extract_pdf_keeps_page_numbers():
    pages = TextExtractHelper.extract_pdf(_pdf("Hello page one", "Second page here"))

    assert pages == [ExtractedPage("Hello page one", page=1), ExtractedPage("Second page here", page=2)]


def test_extract_docx_turns_structure_into_markdown():
    (page,) = TextExtractHelper.extract_docx(_docx())

    assert page.page is None
    assert page.text == "# Trip plan\n\n## Flights\n\nDepart 09:30 from gate D4.\n\n- Passport\n\nDay | City\nMon | Lyon"


def test_extract_markdown_tidies_text():
    # A byte-order mark, Windows line endings, trailing spaces and a run of blank lines.
    data = "﻿# Notes  \r\n\r\n\r\n\r\nBring snacks.\r\n".encode()

    assert TextExtractHelper.extract_markdown(data) == [ExtractedPage("# Notes\n\nBring snacks.")]


def test_unreadable_files_raise_a_clear_error():
    with pytest.raises(TextExtractionError, match="scan"):
        TextExtractHelper.extract_pdf(_pdf(""))  # a page without text, like a scanned image
    with pytest.raises(TextExtractionError):
        TextExtractHelper.extract_pdf(b"not a pdf at all")
    with pytest.raises(TextExtractionError, match=r"\.docx"):
        TextExtractHelper.extract_docx(b"old binary .doc bytes")
    with pytest.raises(TextExtractionError, match="empty"):
        TextExtractHelper.extract_markdown(b"  \r\n ")
