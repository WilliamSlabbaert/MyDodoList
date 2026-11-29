"""TextExtractHelper: PDF, Word and Markdown to text. No database needed. Run from backend/: python -m pytest."""
import pytest
from helpers import make_docx, make_pdf

from app.helpers.text_extract_helper import ExtractedPage, TextExtractHelper, TextExtractionError


def test_extract_pdf_keeps_page_numbers():
    pages = TextExtractHelper.extract_pdf(make_pdf("Hello page one", "Second page here"))

    assert pages == [ExtractedPage("Hello page one", page=1), ExtractedPage("Second page here", page=2)]


def test_extract_docx_turns_structure_into_markdown():
    (page,) = TextExtractHelper.extract_docx(make_docx())

    assert page.page is None
    assert page.text == "# Trip plan\n\n## Flights\n\nDepart 09:30 from gate D4.\n\n- Passport\n\nDay | City\nMon | Lyon"


def test_extract_markdown_tidies_text():
    # A byte-order mark, Windows line endings, trailing spaces and a run of blank lines.
    data = "﻿# Notes  \r\n\r\n\r\n\r\nBring snacks.\r\n".encode()

    assert TextExtractHelper.extract_markdown(data) == [ExtractedPage("# Notes\n\nBring snacks.")]


def test_unreadable_files_raise_a_clear_error():
    with pytest.raises(TextExtractionError, match="scan"):
        TextExtractHelper.extract_pdf(make_pdf(""))  # a page without text, like a scanned image
    with pytest.raises(TextExtractionError):
        TextExtractHelper.extract_pdf(b"not a pdf at all")
    with pytest.raises(TextExtractionError, match=r"\.docx"):
        TextExtractHelper.extract_docx(b"old binary .doc bytes")
    with pytest.raises(TextExtractionError, match="empty"):
        TextExtractHelper.extract_markdown(b"  \r\n ")
