"""Run from backend/: python -m pytest   (`make_client` comes from conftest.py: real Postgres, throwaway schema)"""
import datetime as dt
import json

from app.domain.llm import LLMReply, LLMUnavailableError, ToolCall


def test_task_crud(make_client):
    c = make_client()
    t = c.post("/api/tasks", json={"title": "  Buy milk ", "due": "2026-12-01"}).json()
    assert t == {"id": t["id"], "title": "Buy milk", "due": "2026-12-01", "done": False}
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


def test_event_crud(make_client):
    c = make_client()
    e = c.post("/api/events", json={"title": "Dentist", "date": "2026-12-03", "time": "14:30"}).json()
    assert e["time"] == "14:30:00"
    c.post("/api/events", json={"title": "All-day offsite", "date": "2026-12-03"})
    # all-day events sort first within a day
    assert [x["title"] for x in c.get("/api/events").json()] == ["All-day offsite", "Dentist"]
    assert c.patch(f"/api/events/{e['id']}", json={"time": None}).json()["time"] is None
    assert c.delete(f"/api/events/{e['id']}").status_code == 204
    assert c.get(f"/api/events/{e['id']}").status_code == 404


def test_validation(make_client):
    c = make_client()
    assert c.post("/api/tasks", json={"title": "   "}).status_code == 422
    assert c.post("/api/events", json={"title": "x"}).status_code == 422  # date required
    assert c.post("/api/events", json={"title": "x", "date": "2026-13-40"}).status_code == 422
    t = c.post("/api/tasks", json={"title": "a"}).json()
    assert c.patch(f"/api/tasks/{t['id']}", json={"title": None}).status_code == 422
    assert c.patch(f"/api/tasks/{t['id']}", json={"done": None}).status_code == 422


class FakeLLM:
    """Stands in for the LLMClient port. Replies follow `script` (str = text answer, list = tool calls);
    the last entry repeats. Records every (messages, tools) it was sent."""

    def __init__(self, *script, fail=False):
        self.script = list(script) or ["pong"]
        self.fail, self.calls, self.tools_seen = fail, [], []

    def complete(self, messages, tools=None):
        self.calls.append(list(messages))
        self.tools_seen.append(tools)
        if self.fail:
            raise LLMUnavailableError("provider down")
        step = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        return LLMReply(text=step) if isinstance(step, str) else LLMReply(text="", tool_calls=tuple(step))


def test_chat_offline_mock(make_client, monkeypatch):
    # Clear both so the test never calls a real (paid) provider, even with a key in backend/.env.
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    c = make_client()  # default wiring: real LiteLLMClient in offline mock mode, no provider contacted
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 200
    assert "not connected" in r.json()["reply"]


def test_chat_prepends_system_prompt(make_client):
    llm = FakeLLM()
    c = make_client(llm=llm)
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "  hello "}]})
    assert r.json() == {"reply": "pong"}
    sent = llm.calls[0]
    assert sent[0].role == "system" and "Dodo" in sent[0].content
    assert (sent[1].role, sent[1].content) == ("user", "hello")


def test_chat_errors_and_validation(make_client):
    c = make_client(llm=FakeLLM("unused", fail=True))
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 503 and "provider down" not in r.text  # no provider details leak
    assert c.post("/api/chat", json={"messages": []}).status_code == 422
    assert c.post("/api/chat", json={"messages": [{"role": "system", "content": "x"}]}).status_code == 422
    assert c.post("/api/chat", json={"messages": [{"role": "user", "content": "   "}]}).status_code == 422


def test_llm_selection_from_env(monkeypatch):
    """Which model/key LiteLLM gets, decided purely from config (no network call)."""
    from app.main import default_llm

    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    assert default_llm().mock_response is not None  # no LLM_MODEL -> offline mock, even with a key

    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")  # model name exactly as in .env
    llm = default_llm()
    assert (llm.model, llm.api_key, llm.mock_response) == ("claude-haiku-5-5", "sk-ant-test", None)

    monkeypatch.setenv("LLM_MODEL", "anthropic/claude-sonnet-5-5")
    assert (default_llm().model, default_llm().api_key) == ("anthropic/claude-sonnet-5-5", "sk-ant-test")

    monkeypatch.setenv("LLM_MODEL", "openai/gpt-4o-mini")
    assert default_llm().api_key is None  # Anthropic key is never sent to another provider


def _seed(c, today):
    c.post("/api/tasks", json={"title": "Pay rent", "due": str(today)})
    c.post("/api/tasks", json={"title": "Old thing", "due": str(today - dt.timedelta(days=2))})
    c.post("/api/tasks", json={"title": "Someday idea"})
    done = c.post("/api/tasks", json={"title": "Already done", "due": str(today)}).json()
    c.patch(f"/api/tasks/{done['id']}", json={"done": True})
    c.post("/api/events", json={"title": "Standup", "date": str(today), "time": "09:30"})
    c.post("/api/events", json={"title": "Far away trip", "date": str(today + dt.timedelta(days=40))})


def test_chat_tool_loop_reads_only_what_was_asked(make_client):
    today = dt.date.today()
    llm = FakeLLM(
        [ToolCall("c1", "list_events", {"from": str(today), "to": str(today)})],  # 1st reply: ask for today's events
        "You have Standup at 09:30.",  # 2nd reply: final answer
    )
    c = make_client(llm=llm)
    _seed(c, today)

    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "Give me today's events"}]})
    assert r.json() == {"reply": "You have Standup at 09:30."}
    assert len(llm.calls) == 2  # one tool round, then the answer
    assert {t.name for t in llm.tools_seen[0]} == {"list_tasks", "list_events"}
    assert f"Today is {today:%A %Y-%m-%d}" in llm.calls[0][0].content  # model gets the date, not the data

    second = llm.calls[1]
    assert second[-2].role == "assistant" and second[-2].tool_calls[0].name == "list_events"
    result = second[-1]
    assert (result.role, result.tool_call_id) == ("tool", "c1")
    events = json.loads(result.content)["events"]
    assert events == [{"title": "Standup", "date": str(today), "time": "09:30"}]  # far-away event filtered out
    assert "Pay rent" not in result.content  # tasks weren't read: only the requested tool ran


def test_chat_tools_filters_and_errors(make_client):
    today = dt.date.today()
    llm = FakeLLM(
        [
            ToolCall("a", "list_tasks", {"from": str(today - dt.timedelta(days=7)), "to": str(today)}),
            ToolCall("b", "list_tasks", {"status": "all"}),
            ToolCall("c", "delete_everything", {}),  # not a tool we offer
            ToolCall("d", "list_events", {"from": "not-a-date"}),
            ToolCall("e", "list_tasks", {"user_id": 7}),  # unexpected argument
            ToolCall("f", "list_tasks", None),  # model sent broken JSON
        ],
        "done",
    )
    c = make_client(llm=llm)
    _seed(c, today)
    c.post("/api/chat", json={"messages": [{"role": "user", "content": "What's open this week?"}]})

    results = {m.tool_call_id: json.loads(m.content) for m in llm.calls[1] if m.role == "tool"}
    assert [t["title"] for t in results["a"]["tasks"]] == ["Old thing", "Pay rent"]  # open, in range, undated left out
    assert {t["title"] for t in results["b"]["tasks"]} == {"Pay rent", "Old thing", "Someday idea", "Already done"}
    assert "unknown tool" in results["c"]["error"]
    assert "invalid arguments" in results["d"]["error"]
    assert "unknown argument" in results["e"]["error"]
    assert "not valid JSON" in results["f"]["error"]


def test_chat_stops_after_too_many_tool_rounds(make_client):
    llm = FakeLLM([ToolCall("x", "list_tasks", {})])  # never answers in text
    c = make_client(llm=llm)
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "loop forever"}]})
    assert r.status_code == 200 and "couldn't work that out" in r.json()["reply"]
    assert len(llm.calls) == 5  # MAX_TOOL_ROUNDS
