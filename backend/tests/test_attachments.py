"""Files attached to events: /api/events/{id}/attachments. Run from backend/: python -m pytest."""
from app.application.services import attachment_service


def _event(client) -> int:
    return client.post("/api/events", json={"title": "Trip", "starts_at": "2026-12-03T09:00:00Z"}).json()["id"]


def test_attachment_upload_download_delete(make_client):
    c = make_client()
    event_id = _event(c)
    url = f"/api/events/{event_id}/attachments"

    # Browsers on Windows may send a full path; only the file name is kept.
    up = c.post(url, files={"file": (r"C:\tmp\tickets.html", b"<script>alert(1)</script>", "text/html")})

    assert up.status_code == 201
    meta = up.json()
    assert (meta["filename"], meta["content_type"], meta["size"]) == ("tickets.html", "text/html", 25)
    listed = c.get(url).json()
    assert listed == [{k: meta[k] for k in ("id", "filename", "content_type", "size")}]
    assert meta["search_chunks"] == 0 and "not searchable" in meta["search_warning"]  # .html isn't a text document
    download = c.get(f"{url}/{meta['id']}")
    assert download.content == b"<script>alert(1)</script>"
    # Served as a download, never rendered as a page (an uploaded HTML file must not run scripts).
    assert download.headers["content-type"] == "application/octet-stream"
    assert download.headers["content-disposition"].startswith("attachment;")
    assert c.delete(f"{url}/{meta['id']}").status_code == 204
    assert c.get(f"{url}/{meta['id']}").status_code == 404


def test_attachment_limits_and_scoping(make_client, monkeypatch):
    monkeypatch.setattr(attachment_service, "MAX_ATTACHMENT_BYTES", 10)
    c = make_client()
    event_id, other_id = _event(c), _event(c)
    url = f"/api/events/{event_id}/attachments"

    assert c.post(url, files={"file": ("big.txt", b"x" * 11)}).status_code == 422
    assert c.post(url, files={"file": ("empty.txt", b"")}).status_code == 422
    for i in range(attachment_service.MAX_ATTACHMENTS_PER_EVENT):
        assert c.post(url, files={"file": (f"{i}.txt", b"ok")}).status_code == 201
    assert c.post(url, files={"file": ("one-too-many.txt", b"ok")}).status_code == 422
    assert c.post("/api/events/999999/attachments", files={"file": ("a.txt", b"ok")}).status_code == 404

    # An attachment id only works under its own event.
    first = c.get(url).json()[0]["id"]
    assert c.get(f"/api/events/{other_id}/attachments/{first}").status_code == 404
    # Deleting the event deletes its files (ON DELETE CASCADE).
    c.delete(f"/api/events/{event_id}")
    assert c.get(f"{url}/{first}").status_code == 404
