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


class FakeLLM:
    """Stands in for the LLMClient port; records what the service sent."""

    def __init__(self, reply="pong", fail=False):
        self.reply, self.fail, self.calls = reply, fail, []

    def complete(self, messages):
        from app.domain.llm import LLMUnavailableError

        self.calls.append(messages)
        if self.fail:
            raise LLMUnavailableError("provider down")
        return self.reply


def test_chat_offline_mock(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    c = client()  # default wiring: real LiteLLMClient in offline mock mode, no provider contacted
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 200
    assert "not connected" in r.json()["reply"]


def test_chat_prepends_system_prompt():
    llm = FakeLLM()
    c = TestClient(create_app(":memory:", llm=llm))
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "  hello "}]})
    assert r.json() == {"reply": "pong"}
    sent = llm.calls[0]
    assert sent[0].role == "system" and "Dodo" in sent[0].content
    assert (sent[1].role, sent[1].content) == ("user", "hello")


def test_chat_errors_and_validation():
    c = TestClient(create_app(":memory:", llm=FakeLLM(fail=True)))
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 503 and "provider down" not in r.text  # no provider details leak
    assert c.post("/api/chat", json={"messages": []}).status_code == 422
    assert c.post("/api/chat", json={"messages": [{"role": "system", "content": "x"}]}).status_code == 422
    assert c.post("/api/chat", json={"messages": [{"role": "user", "content": "   "}]}).status_code == 422
