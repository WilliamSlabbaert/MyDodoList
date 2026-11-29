"""API layer: HTTP routes for files attached to an event. Delegates to AttachmentService."""
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response, UploadFile

from app.api.schemas import AttachmentOut, AttachmentUploadOut, ChunkOut, IndexOut
from app.application.services.attachment_service import MAX_ATTACHMENT_BYTES, AttachmentService
from app.domain.models.attachment import Attachment
from app.domain.models.document_chunk import DocumentChunk


def get_attachment_service(request: Request) -> AttachmentService:
    return request.app.state.attachment_service


Service = Annotated[AttachmentService, Depends(get_attachment_service)]
router = APIRouter(prefix="/api/events/{event_id}/attachments", tags=["attachments"])


@router.get("", response_model=list[AttachmentOut])
def list_attachments(event_id: int, svc: Service) -> list[Attachment]:
    return svc.list(event_id)


@router.post("", response_model=AttachmentUploadOut, status_code=201)
def upload_attachment(event_id: int, file: UploadFile, svc: Service) -> AttachmentUploadOut:
    # A plain (sync) route: indexing calls the embedding provider and the database, and FastAPI runs sync routes
    # in a worker thread, so a slow upload doesn't block other requests.
    # Read one byte past the limit: enough for the service to reject an oversized file without loading all of it.
    data = file.file.read(MAX_ATTACHMENT_BYTES + 1)
    attachment, index = svc.add(event_id, file.filename or "file", file.content_type or "", data)
    return AttachmentUploadOut(
        **AttachmentOut.model_validate(attachment).model_dump(),
        search_chunks=index.chunks,
        search_warning=index.warning,
    )


@router.get("/{attachment_id}")
def download_attachment(event_id: int, attachment_id: int, svc: Service) -> Response:
    attachment, data = svc.get_file(event_id, attachment_id)
    # Always a download, never rendered: an uploaded HTML or SVG file must not run as a page on our origin.
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(attachment.filename)}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/{attachment_id}/chunks", response_model=list[ChunkOut])
def list_attachment_chunks(event_id: int, attachment_id: int, svc: Service) -> list[DocumentChunk]:
    return svc.chunks(event_id, attachment_id)


@router.post("/{attachment_id}/index", response_model=IndexOut)
def reindex_attachment(event_id: int, attachment_id: int, svc: Service) -> IndexOut:
    index = svc.reindex(event_id, attachment_id)
    return IndexOut(search_chunks=index.chunks, search_warning=index.warning)


@router.delete("/{attachment_id}", status_code=204)
def delete_attachment(event_id: int, attachment_id: int, svc: Service) -> None:
    svc.delete(event_id, attachment_id)
