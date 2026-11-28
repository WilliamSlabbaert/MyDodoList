"""Task endpoints. Run from backend/: python -m pytest (`make_client` is in conftest.py)."""


def test_task_crud(make_client):
    c = make_client()
    t = c.post("/api/tasks", json={"title": "  Buy milk ", "due": "2026-12-01"}).json()
    assert t == {"id": t["id"], "title": "Buy milk", "due": "2026-12-01", "done": False}  # title trimmed
    assert c.patch(f"/api/tasks/{t['id']}", json={"done": True}).json()["done"] is True
    assert c.patch(f"/api/tasks/{t['id']}", json={"due": None}).json()["due"] is None
    assert c.get(f"/api/tasks/{t['id']}").json()["title"] == "Buy milk"
    assert len(c.get("/api/tasks").json()) == 1
    assert c.delete(f"/api/tasks/{t['id']}").status_code == 204
    assert c.get(f"/api/tasks/{t['id']}").status_code == 404
    assert c.delete(f"/api/tasks/{t['id']}").status_code == 404


def test_task_ordering(make_client):
    c = make_client()
    for title, due in [("later", "2026-12-10"), ("no date", None), ("sooner", "2026-12-01")]:
        c.post("/api/tasks", json={"title": title, "due": due})
    done = c.post("/api/tasks", json={"title": "finished", "due": "2026-11-01"}).json()
    c.patch(f"/api/tasks/{done['id']}", json={"done": True})
    # open tasks first, by due date with undated last; done tasks at the end
    assert [t["title"] for t in c.get("/api/tasks").json()] == ["sooner", "later", "no date", "finished"]


def test_task_validation(make_client):
    c = make_client()
    assert c.post("/api/tasks", json={"title": "   "}).status_code == 422
    assert c.post("/api/tasks", json={"title": "x", "due": "2026-13-40"}).status_code == 422
    t = c.post("/api/tasks", json={"title": "a"}).json()
    # explicit null is rejected for required fields
    assert c.patch(f"/api/tasks/{t['id']}", json={"title": None}).status_code == 422
    assert c.patch(f"/api/tasks/{t['id']}", json={"done": None}).status_code == 422
