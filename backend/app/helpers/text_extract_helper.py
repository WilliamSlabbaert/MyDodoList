"""Helpers: turn uploaded files (PDF, Word, Markdown) into plain text for chunking.

Word headings become Markdown headings ("## Budget") so the document's structure survives,
and PDF text keeps its page number so answers can cite "page 4".
"""
import io
from dataclasses import dataclass
from pathlib import PurePath

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader
from pypdf.errors import PdfReadError


@dataclass(frozen=True)
class ExtractedPage:
    """Text from one part of a document. `page` is the 1-based PDF page; None for formats without pages."""

    text: str
    page: int | None = None


class TextExtractionError(Exception):
    """The file couldn't be read as text: damaged, password-protected, or (for PDFs) scanned images only."""


class TextExtractHelper:
    @staticmethod
    def as_text(pages: list[ExtractedPage]) -> str:
        """All pages as one text for a model to read; PDF pages are labelled "[Page 2]" so answers can cite them."""
        return "\n\n".join(f"[Page {page.page}]\n{page.text}" if page.page else page.text for page in pages)

    @staticmethod
    def extract(filename: str, data: bytes) -> list[ExtractedPage]:
        """Text of a .pdf, .docx, .md, .markdown or .txt file, picking the reader by extension (any case).
        Raises TextExtractionError for other types (old .doc files get a hint to save as .docx)."""
        extension = PurePath(filename).suffix.lower()
        if extension == ".doc":
            raise TextExtractionError("old .doc files can't be read: save the file as .docx")
        readers = {
            ".pdf": TextExtractHelper.extract_pdf,
            ".docx": TextExtractHelper.extract_docx,
            ".md": TextExtractHelper.extract_markdown,
            ".markdown": TextExtractHelper.extract_markdown,
            ".txt": TextExtractHelper.extract_markdown,
        }
        reader = readers.get(extension)
        if reader is None:
            raise TextExtractionError(f"unsupported file type {extension or '(none)'!r}: use .pdf, .docx, .md or .txt")
        return reader(data)

    @staticmethod
    def extract_pdf(data: bytes) -> list[ExtractedPage]:
        """One ExtractedPage per PDF page that has text. Empty pages are skipped."""
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise TextExtractionError("the PDF is password-protected")
            pages = [
                ExtractedPage(text=_clean(page.extract_text() or ""), page=number)
                for number, page in enumerate(reader.pages, start=1)
            ]
        except PdfReadError as exc:
            raise TextExtractionError(f"the PDF couldn't be read ({exc})") from exc
        with_text = [p for p in pages if p.text]
        if not with_text:
            # A scanned PDF is just images of pages: there is no text layer to read without OCR.
            raise TextExtractionError("no text found in the PDF (is it a scan?)")
        return with_text

    @staticmethod
    def extract_docx(data: bytes) -> list[ExtractedPage]:
        """The whole Word document as one Markdown-style text, in reading order (paragraphs and tables).
        Only .docx: the old binary .doc format can't be read."""
        try:
            document = docx.Document(io.BytesIO(data))
        except Exception as exc:  # python-docx raises several unrelated types for a non-.docx file
            raise TextExtractionError("the file isn't a readable .docx (old .doc files: save them as .docx)") from exc
        blocks = []
        for block in document.iter_inner_content():
            text = _table_to_text(block) if isinstance(block, Table) else _paragraph_to_text(block)
            if text:
                blocks.append(text)
        text = _clean("\n\n".join(blocks))
        if not text:
            raise TextExtractionError("no text found in the Word document")
        return [ExtractedPage(text=text)]

    @staticmethod
    def extract_markdown(data: bytes) -> list[ExtractedPage]:
        """Markdown (or plain text) is already text: decode it and tidy line endings."""
        # utf-8-sig drops the byte-order mark some Windows editors add; undecodable bytes become "?" marks.
        text = _clean(data.decode("utf-8-sig", errors="replace"))
        if not text:
            raise TextExtractionError("the file is empty")
        return [ExtractedPage(text=text)]


def _paragraph_to_text(paragraph: Paragraph) -> str:
    """A Word paragraph as Markdown: "Heading 2" style -> "## ...", "Title" -> "# ...", list styles -> "- ..."."""
    text = paragraph.text.strip()
    style = paragraph.style.name if paragraph.style is not None else ""
    if not text:
        return ""
    if style == "Title":
        return f"# {text}"
    if style.startswith("Heading ") and style.removeprefix("Heading ").isdigit():
        level = min(int(style.removeprefix("Heading ")), 6)
        return f"{'#' * level} {text}"
    if style.startswith("List"):
        return f"- {text}"
    return text


def _table_to_text(table: Table) -> str:
    """A Word table as one line per row, cells separated by " | "."""
    rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
    return "\n".join(row for row in rows if row.strip(" |"))


def _clean(text: str) -> str:
    """Unify line endings, strip trailing spaces, and collapse runs of blank lines into one."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    cleaned: list[str] = []
    for line in lines:
        if line or (cleaned and cleaned[-1]):
            cleaned.append(line)
    return "\n".join(cleaned).strip()
