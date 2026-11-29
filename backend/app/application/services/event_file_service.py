"""Application layer: read the files attached to an event as text, so Dodo can answer from them.

The text is extracted from the stored files each time it's asked for (not from the search chunks), so it works even
when file search is switched off, and reads cleanly, without the sentences chunks repeat for overlap.
"""
from dataclasses import dataclass

from app.application.services.attachment_service import AttachmentService
from app.helpers.text_extract_helper import TextExtractHelper, TextExtractionError

# Text handed to the model per call, for all of the event's files together (about 5,000 tokens), so one question
# can't cost too much. Files beyond the budget are listed with a note instead of their text.
MAX_EVENT_FILES_CHARS = 20_000


@dataclass(frozen=True)
class EventFileText:
    """One attached file as Dodo gets to see it."""

    filename: str
    content_type: str
    text: str | None  # None = not read (not a document, unreadable, or over the budget); `note` says why
    note: str | None = None


class EventFileService:
    def __init__(self, attachments: AttachmentService) -> None:
        self.attachments = attachments

    def read(self, event_id: int) -> list[EventFileText]:
        """The text of every file on the event, oldest first, within MAX_EVENT_FILES_CHARS in total.
        Raises NotFoundError when the event doesn't exist."""
        budget = MAX_EVENT_FILES_CHARS
        files: list[EventFileText] = []
        for attachment in self.attachments.list(event_id):
            _, data = self.attachments.get_file(event_id, attachment.id)
            file, used = _read_one(attachment.filename, attachment.content_type, data, budget)
            files.append(file)
            budget -= used
        return files

    def filenames_by_event(self, event_ids: list[int]) -> dict[int, list[str]]:
        """For each given event that has files, their names (so Dodo can see which events have something to read)."""
        return self.attachments.filenames_by_event(event_ids)


def _read_one(filename: str, content_type: str, data: bytes, budget: int) -> tuple[EventFileText, int]:
    """One file's text within the remaining budget, and how much of the budget it used."""
    try:
        text = TextExtractHelper.as_text(TextExtractHelper.extract(filename, data))
    except TextExtractionError as exc:
        return EventFileText(filename, content_type, None, note=str(exc)), 0
    if budget <= 0:
        return EventFileText(filename, content_type, None, note="not read: the event's other files used up the space"), 0
    if len(text) > budget:
        return EventFileText(filename, content_type, text[:budget], note="only the first part was read (too long)"), budget
    return EventFileText(filename, content_type, text), len(text)
