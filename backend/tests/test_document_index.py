"""Uploads become searchable: file -> text -> chunks -> vectors -> Postgres (pgvector) -> search.
Uses the FakeEmbedder from conftest, so no provider is called. Run from backend/: python -m pytest."""
from helpers import FakeEmbedder, make_pdf

OFFSITE = b"""# Team offsite

## Travel
We leave on Monday at 08:00. The bus waits at the main entrance. Bring your badge.

## Food
Dinner is at Luigi's on Tuesday. Tell us about allergies by Friday."""


def _event(client, title: str = "Offsite") -> int:
    return client.post("/api/events", json={"title": title, "starts_at": "2026-12-03T09:00:00Z"}).json()["id"]


def _upload(client, event_id: int, filename: str, data: bytes) -> dict:
    response = client.post(f"/api/events/{event_id}/attachments", files={"file": (filename, data)})
    assert response.status_code == 201
    return response.json()


def test_upload_is_chunked_stored_and_searchable(make_client):
    c = make_client()
    event_id = _event(c)

    uploaded = _upload(c, event_id, "offsite.md", OFFSITE)

    assert uploaded["search_chunks"] >= 1 and uploaded["search_warning"] is None
    chunks = c.get(f"/api/events/{event_id}/attachments/{uploaded['id']}/chunks").json()
    assert len(chunks) == uploaded["search_chunks"]
    assert chunks[0]["heading"] == "Travel" and "bus waits at the main entrance" in chunks[0]["text"]
    assert "embedding" not in chunks[0]  # vectors stay in the database

    results = c.get("/api/search", params={"q": "where does the bus wait"}).json()
    assert results[0]["filename"] == "offsite.md" and results[0]["event_id"] == event_id
    assert "bus waits" in results[0]["text"] and 0 < results[0]["score"] <= 1


def test_search_ranks_by_meaning_and_can_stay_in_one_event(make_client):
    c = make_client()
    offsite, conference = _event(c, "Offsite"), _event(c, "Conference")
    _upload(c, offsite, "offsite.md", OFFSITE)
    _upload(c, conference, "conference.pdf", make_pdf("Keynote starts at nine in hall A.", "The shuttle runs hourly."))

    keynote = c.get("/api/search", params={"q": "when does the keynote start"}).json()
    only_offsite = c.get("/api/search", params={"q": "when does the keynote start", "event_id": offsite}).json()

    assert keynote[0]["filename"] == "conference.pdf" and keynote[0]["page"] == 1
    assert only_offsite and {r["event_id"] for r in only_offsite} == {offsite}


def test_files_that_are_not_documents_are_kept_but_not_searchable(make_client):
    c = make_client()
    event_id = _event(c)

    photo = _upload(c, event_id, "photo.png", b"\x89PNG not really an image")

    assert photo["search_chunks"] == 0 and "unsupported file type '.png'" in photo["search_warning"]
    assert c.get(f"/api/events/{event_id}/attachments").json()[0]["filename"] == "photo.png"  # still attached
    assert c.get(f"/api/events/{event_id}/attachments/{photo['id']}/chunks").json() == []


def test_provider_outage_keeps_the_upload_and_reindex_fixes_it_later(make_client):
    c = make_client(embedder=FakeEmbedder(fail=True))
    event_id = _event(c)

    uploaded = _upload(c, event_id, "offsite.md", OFFSITE)

    assert uploaded["search_chunks"] == 0 and "unavailable" in uploaded["search_warning"]
    # The provider is back: rebuild the chunks from the stored file.
    c.app.state.document_index_service.embedder = FakeEmbedder()
    reindexed = c.post(f"/api/events/{event_id}/attachments/{uploaded['id']}/index").json()
    assert reindexed == {"search_chunks": uploaded_chunks(c, event_id, uploaded["id"]), "search_warning": None}
    assert reindexed["search_chunks"] >= 1


def uploaded_chunks(client, event_id: int, attachment_id: int) -> int:
    return len(client.get(f"/api/events/{event_id}/attachments/{attachment_id}/chunks").json())


def test_deleting_the_file_or_event_deletes_its_chunks(make_client):
    c = make_client()
    event_id = _event(c)
    first = _upload(c, event_id, "offsite.md", OFFSITE)
    second = _upload(c, event_id, "copy.md", OFFSITE)

    c.delete(f"/api/events/{event_id}/attachments/{first['id']}")
    assert {r["filename"] for r in c.get("/api/search", params={"q": "bus"}).json()} == {"copy.md"}

    c.delete(f"/api/events/{event_id}")  # ON DELETE CASCADE: event -> attachments -> chunks
    assert c.get("/api/search", params={"q": "bus"}).json() == []
    assert second["search_chunks"] >= 1


def test_file_search_is_off_without_an_embedding_model(make_client, monkeypatch):
    monkeypatch.setenv("EMBEDDING_MODEL", "")
    c = make_client(embedder=None)  # None = use the configured model, and there is none
    event_id = _event(c)

    uploaded = _upload(c, event_id, "offsite.md", OFFSITE)

    assert uploaded["search_chunks"] == 0 and "file search is off" in uploaded["search_warning"]
    assert c.get("/api/search", params={"q": "bus"}).json() == []
