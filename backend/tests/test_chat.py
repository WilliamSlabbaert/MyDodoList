"""The chat endpoint and ChatService loop: system prompt, tool rounds, limits and errors.
What each tool returns is covered in test_chat_tools.py."""
import datetime as dt

from helpers import FakeLLM, ask, seed_tasks_and_events, tool_results

from app.api.rate_limit import RateLimiter
from app.domain.llm import ToolCall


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
    assert r.json() == {"reply": "pong", "actions": [], "files": []}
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
    bad_tz = {"messages": [{"role": "user", "content": "hi"}], "timezone": "Mars/Olympus"}
    assert c.post("/api/chat", json=bad_tz).status_code == 422


def test_chat_tool_loop_reads_only_what_was_asked(make_client):
    today = dt.datetime.now(dt.UTC).date()
    llm = FakeLLM(
        [ToolCall("c1", "list_events", {"from": str(today), "to": str(today)})],  # 1st reply: ask for today's events
        "You have Standup at 09:30.",  # 2nd reply: final answer
    )
    c = make_client(llm=llm)
    seed_tasks_and_events(c, today)

    r = ask(c, "Give me today's events")

    assert r.json() == {"reply": "You have Standup at 09:30.", "actions": [], "files": []}
    assert len(llm.calls) == 2  # one tool round, then the answer
    offered = {t.name for t in llm.tools_seen[0]}
    assert offered == {
        "list_tasks", "list_events", "count_tasks", "count_events", "create_task", "create_event", "read_event_files",
        "search_files",
    }
    assert f"Today is {today:%A %d/%m/%Y}" in llm.calls[0][0].content  # model gets the date, not the data

    second = llm.calls[1]
    assert second[-2].role == "assistant" and second[-2].tool_calls[0].name == "list_events"
    result = second[-1]
    assert (result.role, result.tool_call_id) == ("tool", "c1")
    events = tool_results(llm)["c1"]["events"]
    assert [{k: v for k, v in e.items() if k != "id"} for e in events] == [
        {"title": "Standup", "date": str(today), "time": "09:30"}  # far-away event filtered out
    ]
    assert isinstance(events[0]["id"], int)  # so Dodo can ask for this event's files
    assert "Pay rent" not in result.content  # tasks weren't read: only the requested tool ran


def test_chat_stops_after_too_many_tool_rounds(make_client):
    llm = FakeLLM([ToolCall("x", "list_tasks", {})])  # never answers in text
    c = make_client(llm=llm)
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "loop forever"}]})
    assert r.status_code == 200 and "couldn't work that out" in r.json()["reply"]
    assert len(llm.calls) == 5  # MAX_TOOL_ROUNDS


def test_chat_write_cap_per_message(make_client):
    calls = [ToolCall(f"c{i}", "create_task", {"title": f"Task {i}"}) for i in range(7)]
    llm = FakeLLM(calls, "done")
    c = make_client(llm=llm)

    r = ask(c, "add seven tasks")

    assert len(r.json()["actions"]) == 5  # MAX_WRITES_PER_MESSAGE
    assert len(c.get("/api/tasks").json()) == 5
    errors = [result for result in tool_results(llm).values() if "error" in result]
    assert len(errors) == 2 and "at most 5 additions" in errors[0]["error"]


def test_chat_rate_limit(make_client):
    c = make_client(llm=FakeLLM("hi"), chat_rate_limit=2)
    assert [ask(c, "one").status_code, ask(c, "two").status_code] == [200, 200]
    r = ask(c, "three")
    assert r.status_code == 429 and "too quickly" in r.json()["detail"]
    assert 1 <= int(r.headers["Retry-After"]) <= 60
    assert c.get("/api/tasks").status_code == 200  # only the chat is limited


def test_rate_limiter_window():
    now = [0.0]
    limiter = RateLimiter(limit=2, window=60, clock=lambda: now[0])
    assert limiter.hit("a") is None and limiter.hit("a") is None
    assert limiter.hit("a") == 60  # full: next slot in 60s
    assert limiter.hit("b") is None  # other clients are counted separately
    now[0] = 60.0  # the first two hits have left the window
    assert limiter.hit("a") is None
