"""Run from backend/: python -m pytest"""
from fastapi.testclient import TestClient

from app.main import create_app


def client() -> TestClient:
    return TestClient(create_app(":memory:"))


def test_task_crud():
    c = client()
    t = c.post("/api/tasks", json={"title": "  Buy milk ", "due": "2026-12-01"}).json()
    assert t == {"id": t["id"], "title": "Buy milk", "due": "2026-12-01", "done": False}
    assert c.patch(f"/api/tasks/{t['id']}", json={"done": True}).json()["done"] is True
    assert c.patch(f"/api/tasks/{t['id']}", json={"due": None}).json()["due"] is None
    assert c.get(f"/api/tasks/{t['id']}").json()["title"] == "Buy milk"
    assert len(c.get("/api/tasks").json()) == 1
    assert c.delete(f"/api/tasks/{t['id']}").status_code == 204
    assert c.get(f"/api/tasks/{t['id']}").status_code == 404
    assert c.delete(f"/api/tasks/{t['id']}").status_code == 404


def test_event_crud():
    c = client()
    e = c.post("/api/events", json={"title": "Dentist", "date": "2026-12-03", "time": "14:30"}).json()
    assert e["time"] == "14:30:00"
    assert c.patch(f"/api/events/{e['id']}", json={"time": None}).json()["time"] is None
    assert c.get("/api/events").json()[0]["date"] == "2026-12-03"
    assert c.delete(f"/api/events/{e['id']}").status_code == 204


def test_validation():
    c = client()
    assert c.post("/api/tasks", json={"title": "   "}).status_code == 422
    assert c.post("/api/events", json={"title": "x"}).status_code == 422  # date required
    assert c.post("/api/events", json={"title": "x", "date": "2026-13-40"}).status_code == 422
    t = c.post("/api/tasks", json={"title": "a"}).json()
    assert c.patch(f"/api/tasks/{t['id']}", json={"title": None}).status_code == 422
    assert c.patch(f"/api/tasks/{t['id']}", json={"done": None}).status_code == 422
