"""API layer: search the text of event files by meaning. Delegates to DocumentIndexService."""
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.rate_limit import chat_rate_limit
from app.api.schemas import SearchResultOut
from app.application.services.document_index_service import MAX_SEARCH_RESULTS, DocumentIndexService


def get_document_index_service(request: Request) -> DocumentIndexService:
    return request.app.state.document_index_service


Service = Annotated[DocumentIndexService, Depends(get_document_index_service)]
router = APIRouter(prefix="/api/search", tags=["search"])


# Each search embeds the question with a paid provider, so it shares the chat's per-client rate limit.
@router.get("", response_model=list[SearchResultOut], dependencies=[Depends(chat_rate_limit)])
def search_files(
    svc: Service,
    q: Annotated[str, Query(min_length=1, max_length=500, description="The question or words to look for")],
    limit: Annotated[int, Query(ge=1, le=MAX_SEARCH_RESULTS)] = 5,
    event_id: int | None = None,
) -> list[SearchResultOut]:
    return [
        SearchResultOut(
            event_id=match.event_id,
            attachment_id=match.chunk.attachment_id,
            filename=match.filename,
            chunk_index=match.chunk.index,
            page=match.chunk.page,
            heading=match.chunk.heading,
            text=match.chunk.text,
            score=round(match.score, 4),
        )
        for match in svc.search(q, limit, event_id)
    ]
