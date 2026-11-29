"""Application layer: files attached to a chat message.

Each file's text is read so Dodo can use it for that one reply, then discarded. Only the file's name, type and size
are kept (logged in the chat_files table).
"""
from dataclasses import dataclass

from app.application.errors import InvalidInputError
from app.domain.models.chat_file import ChatFile
from app.domain.repositories.chat_file_repository import ChatFileRepository
from app.helpers.text_extract_helper import TextExtractHelper, TextExtractionError

MAX_CHAT_FILES = 5
MAX_CHAT_FILE_BYTES = 10 * 1024 * 1024  # 10 MB, the same limit as event attachments
# Text handed to the model per file (about 5,000 tokens): enough for agendas, tickets and notes, while a huge
# document can't blow up the cost of one message. Longer files are cut, and Dodo is told so.
MAX_CHAT_FILE_CHARS = 20_000


@dataclass(frozen=True)
class ChatFileUpload:
    """A file as it arrived with a chat message."""

    filename: str
    content_type: str
    data: bytes


@dataclass(frozen=True)
class ReadChatFile:
    """A logged chat file plus what Dodo gets to see of it for this one reply."""

    record: ChatFile
    text: str | None  # None = the file couldn't be read as text
    note: str | None = None  # why it couldn't be read, or that it was cut short


class ChatFileService:
    def __init__(self, repo: ChatFileRepository) -> None:
        self.repo = repo

    def read(self, uploads: list[ChatFileUpload]) -> list[ReadChatFile]:
        """Check the limits for all files first, then log each one (name and type only) and read its text.
        A file that isn't a readable document (a photo, a scan) is still logged; its note says why it wasn't read."""
        _check_limits(uploads)
        return [self._log_and_read(upload) for upload in uploads]

    def recent(self, limit: int = 20) -> list[ChatFile]:
        """The most recently attached chat files, newest first."""
        return self.repo.list_recent(limit)

    def _log_and_read(self, upload: ChatFileUpload) -> ReadChatFile:
        filename = _clean_filename(upload.filename)
        record = self.repo.add(filename, upload.content_type or "application/octet-stream", len(upload.data))
        try:
            pages = TextExtractHelper.extract(filename, upload.data)
        except TextExtractionError as exc:
            return ReadChatFile(record, text=None, note=str(exc))
        # PDF pages are labelled, so Dodo can say where it found something.
        text = "\n\n".join(f"[Page {page.page}]\n{page.text}" if page.page else page.text for page in pages)
        if len(text) > MAX_CHAT_FILE_CHARS:
            return ReadChatFile(record, text[:MAX_CHAT_FILE_CHARS], note="only the first part was read (file too long)")
        return ReadChatFile(record, text)


def _check_limits(uploads: list[ChatFileUpload]) -> None:
    if len(uploads) > MAX_CHAT_FILES:
        raise InvalidInputError(f"you can attach at most {MAX_CHAT_FILES} files per message")
    for upload in uploads:
        if not upload.data:
            raise InvalidInputError(f"{upload.filename!r} is empty")
        if len(upload.data) > MAX_CHAT_FILE_BYTES:
            raise InvalidInputError(f"{upload.filename!r} is larger than {MAX_CHAT_FILE_BYTES // (1024 * 1024)} MB")


def _clean_filename(filename: str) -> str:
    """Keep only the last path segment (some browsers send a full path) and cap the length.
    (Same rule as attachment_service; two short copies read better than a shared module for one line.)"""
    name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:255] or "file"
