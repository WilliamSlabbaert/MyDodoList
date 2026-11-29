"""Helpers: cut an uploaded file into overlapping chunks of a fixed number of sentences (the first step of RAG).

Flow: file bytes -> TextExtractHelper (text per page) -> split into sentences, each remembering its page, the
heading above it and how it was separated from the previous one (new paragraph, new line or same line) ->
group MAX_SENTENCES per chunk, each chunk repeating the last OVERLAP_SENTENCES of the one before, so an idea at a
boundary still appears whole in one of them.
"""
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePath

from app.helpers.text_extract_helper import ExtractedPage, TextExtractHelper, TextExtractionError

MAX_SENTENCES = 8  # sentences per chunk
OVERLAP_SENTENCES = 1  # sentences repeated at the start of the next chunk
# Safety cap: text with no sentence ends (a long list, a pasted log) would otherwise be one giant "sentence".
# Longer runs are cut at word boundaries, and each part counts as a sentence.
MAX_SENTENCE_CHARS = 1000

_EXTRACTORS: dict[str, Callable[[bytes], list[ExtractedPage]]] = {
    ".pdf": TextExtractHelper.extract_pdf,
    ".docx": TextExtractHelper.extract_docx,
    ".md": TextExtractHelper.extract_markdown,
    ".markdown": TextExtractHelper.extract_markdown,
    ".txt": TextExtractHelper.extract_markdown,
}
_HEADING = re.compile(r"^#{1,6}\s+(.+)$")  # Markdown headings; TextExtractHelper writes Word headings this way too
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")
# ponytail: a sentence ends at . ! or ? followed by whitespace, so abbreviations like "e.g. this" split early.
# Good enough for chunking; use a real sentence splitter (e.g. pysbd) if that ever matters.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_NEW_PARAGRAPH, _NEW_LINE, _SAME_LINE = "\n\n", "\n", " "


@dataclass(frozen=True)
class Chunk:
    index: int  # 0-based position in the file
    text: str
    filename: str
    page: int | None  # PDF page the chunk's own text starts on; None for Word/Markdown
    heading: str | None  # nearest heading above the chunk's own text, if any


@dataclass(frozen=True)
class _Sentence:
    text: str
    separator: str  # what goes in front of it when chunk text is rebuilt: new paragraph, new line or a space
    page: int | None
    heading: str | None


class ChunkingHelper:
    def __init__(self, max_sentences: int = MAX_SENTENCES, overlap_sentences: int = OVERLAP_SENTENCES) -> None:
        if not 0 <= overlap_sentences < max_sentences:
            raise ValueError("overlap_sentences must be at least 0 and less than max_sentences")
        self.max_sentences = max_sentences
        self.overlap_sentences = overlap_sentences

    def chunk_file(self, filename: str, data: bytes) -> list[Chunk]:
        """Chunks of the file's text, in reading order. Raises TextExtractionError for unsupported or unreadable files."""
        pages = _extract(filename, data)
        sentences = _sentences(pages)
        return self._group(sentences, filename)

    def _group(self, sentences: list[_Sentence], filename: str) -> list[Chunk]:
        """Slide a window of max_sentences over the sentences, moving it forward by (max - overlap) each time.
        A chunk takes its page and heading from its first own sentence (the one after the overlap)."""
        chunks: list[Chunk] = []
        step = self.max_sentences - self.overlap_sentences
        for start in range(0, len(sentences), step):
            window = sentences[start : start + self.max_sentences]
            first_own = window[self.overlap_sentences] if start else window[0]
            chunks.append(Chunk(len(chunks), _rebuild(window), filename, first_own.page, first_own.heading))
            if start + self.max_sentences >= len(sentences):
                break  # this window reached the end; another one would only repeat the overlap
        return chunks


def _extract(filename: str, data: bytes) -> list[ExtractedPage]:
    """Pick the TextExtractHelper function by file extension (case-insensitive)."""
    extension = PurePath(filename).suffix.lower()
    if extension == ".doc":
        raise TextExtractionError("old .doc files can't be read: save the file as .docx")
    extractor = _EXTRACTORS.get(extension)
    if extractor is None:
        raise TextExtractionError(f"unsupported file type {extension or '(none)'!r}: use .pdf, .docx, .md or .txt")
    return extractor(data)


def _sentences(pages: list[ExtractedPage]) -> list[_Sentence]:
    """Every sentence in reading order, tagged with its page, the heading above it and its separator.
    A heading line is not a sentence of its own: it's held back and put in front of the next sentence,
    so a chunk never ends on a bare heading."""
    sentences: list[_Sentence] = []
    heading = None
    held_heading = ""  # heading line(s) waiting for the first sentence under them
    for page in pages:
        for paragraph in _PARAGRAPH_BREAK.split(page.text):
            starts_paragraph = True
            for line in paragraph.splitlines():
                line = line.strip()
                match = _HEADING.match(line)
                if match:
                    heading = match.group(1).strip()
                    held_heading = _NEW_PARAGRAPH.join(filter(None, [held_heading, line]))  # e.g. "# A" then "## B"
                    continue
                starts_line = True
                for text in _split_line(line):
                    separator = _NEW_PARAGRAPH if starts_paragraph else _NEW_LINE if starts_line else _SAME_LINE
                    if held_heading:
                        text, separator, held_heading = f"{held_heading}{_NEW_PARAGRAPH}{text}", _NEW_PARAGRAPH, ""
                    sentences.append(_Sentence(text, separator, page.page, heading))
                    starts_paragraph = starts_line = False
    if held_heading:  # the document ends with a heading: keep it rather than drop text
        sentences.append(_Sentence(held_heading, _NEW_PARAGRAPH, pages[-1].page, heading))
    return sentences


def _split_line(line: str) -> list[str]:
    """The sentences in one line of text, with any sentence over MAX_SENTENCE_CHARS cut at word boundaries."""
    parts: list[str] = []
    for sentence in _SENTENCE_END.split(line):
        if sentence:
            parts.extend(_cut_by_words(sentence))
    return parts


def _cut_by_words(sentence: str) -> list[str]:
    """The sentence itself if it fits; otherwise parts of at most MAX_SENTENCE_CHARS, cut between words
    (a single overlong word, like a long URL, is cut by characters)."""
    if len(sentence) <= MAX_SENTENCE_CHARS:
        return [sentence]
    words: list[str] = []
    for word in sentence.split():
        words.extend(word[i : i + MAX_SENTENCE_CHARS] for i in range(0, len(word), MAX_SENTENCE_CHARS))
    parts: list[str] = []
    for word in words:
        if parts and len(parts[-1]) + 1 + len(word) <= MAX_SENTENCE_CHARS:
            parts[-1] += " " + word
        else:
            parts.append(word)
    return parts


def _rebuild(window: list[_Sentence]) -> str:
    """The chunk's text with its original layout: sentences on one line joined by spaces, lines and paragraphs kept."""
    first, *rest = window
    return first.text + "".join(sentence.separator + sentence.text for sentence in rest)
