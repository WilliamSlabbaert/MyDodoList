"""ChunkingHelper: file -> overlapping chunks of N sentences. No database needed. Run from backend/: python -m pytest."""
import pytest
from helpers import make_docx, make_pdf

from app.helpers import chunking_helper
from app.helpers.chunking_helper import ChunkingHelper
from app.helpers.text_extract_helper import TextExtractHelper, TextExtractionError


def test_short_file_is_one_chunk():
    chunks = ChunkingHelper().chunk_file("notes.md", b"# Packing\n\nBring snacks.")

    assert len(chunks) == 1
    assert (chunks[0].index, chunks[0].text, chunks[0].heading) == (0, "# Packing\n\nBring snacks.", "Packing")
    assert (chunks[0].filename, chunks[0].page) == ("notes.md", None)


def test_chunks_hold_n_sentences_and_overlap_by_m():
    text = " ".join(f"Sentence {n} is here." for n in range(1, 11))  # ten sentences on one line

    chunks = ChunkingHelper(max_sentences=4, overlap_sentences=1).chunk_file("s.txt", text.encode())

    # Windows of 4, each starting with the last sentence of the previous one: 1-4, 4-7, 7-10.
    assert [c.text for c in chunks] == [
        "Sentence 1 is here. Sentence 2 is here. Sentence 3 is here. Sentence 4 is here.",
        "Sentence 4 is here. Sentence 5 is here. Sentence 6 is here. Sentence 7 is here.",
        "Sentence 7 is here. Sentence 8 is here. Sentence 9 is here. Sentence 10 is here.",
    ]
    assert [c.index for c in chunks] == [0, 1, 2]


def test_one_chunk_keeps_the_original_layout():
    # Paragraphs, list lines and table rows come back exactly as extracted when everything fits in one chunk.
    (chunk,) = ChunkingHelper(max_sentences=50).chunk_file("plan.docx", make_docx())

    assert chunk.text == TextExtractHelper.extract_docx(make_docx())[0].text
    assert chunk.heading == "Flights"  # the nearest heading above its first sentence ("Trip plan" is the title)


def test_headings_stay_with_their_sentence():
    text = "## Flights\n\nWe fly Monday. Gate D4.\n\n## Hotel\n\nNear the square. Breakfast at seven."

    chunks = ChunkingHelper(max_sentences=2, overlap_sentences=0).chunk_file("trip.md", text.encode())

    assert [c.text for c in chunks] == [
        "## Flights\n\nWe fly Monday. Gate D4.",
        "## Hotel\n\nNear the square. Breakfast at seven.",
    ]
    assert [c.heading for c in chunks] == ["Flights", "Hotel"]


def test_sentences_without_punctuation_are_capped(monkeypatch):
    monkeypatch.setattr(chunking_helper, "MAX_SENTENCE_CHARS", 50)
    text = " ".join(["word"] * 40) + " " + "x" * 120  # no sentence ends, and one 120-character "word"

    chunks = ChunkingHelper(max_sentences=1, overlap_sentences=0).chunk_file("blob.txt", text.encode())

    assert all(len(c.text) <= 50 for c in chunks)
    assert "".join(c.text for c in chunks).count("x") == 120  # nothing lost


def test_pdf_chunks_keep_their_page():
    pdf = make_pdf("Agenda for day one.", "Speakers for day two.")

    chunks = ChunkingHelper(max_sentences=1, overlap_sentences=0).chunk_file("Agenda.PDF", pdf)

    assert [(c.text, c.page) for c in chunks] == [("Agenda for day one.", 1), ("Speakers for day two.", 2)]


def test_unsupported_types_are_rejected():
    helper = ChunkingHelper()
    with pytest.raises(TextExtractionError, match=r"save the file as \.docx"):
        helper.chunk_file("old.doc", b"...")
    with pytest.raises(TextExtractionError, match="unsupported file type '.exe'"):
        helper.chunk_file("setup.exe", b"...")
    with pytest.raises(TextExtractionError, match="unsupported"):
        helper.chunk_file("no-extension", b"...")


def test_overlap_must_be_smaller_than_the_chunk():
    with pytest.raises(ValueError):
        ChunkingHelper(max_sentences=3, overlap_sentences=3)
