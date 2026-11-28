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


def _utc(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def test_event_crud(make_client):
    c = make_client()
    # Sent with a +01:00 offset, stored and returned as the same instant in UTC.
    e = c.post("/api/events", json={"title": "Dentist", "starts_at": "2026-12-03T14:30:00+01:00"}).json()
    assert _utc(e["starts_at"]) == dt.datetime(2026, 12, 3, 13, 30, tzinfo=dt.UTC) and e["all_day"] is False
    c.post("/api/events", json={"title": "All-day offsite", "starts_at": "2026-12-03T00:00:00Z", "all_day": True})
    assert [x["title"] for x in c.get("/api/events").json()] == ["All-day offsite", "Dentist"]  # by start instant
    moved = c.patch(f"/api/events/{e['id']}", json={"starts_at": "2026-12-04T00:00:00Z", "all_day": True}).json()
    assert moved["all_day"] is True and _utc(moved["starts_at"]) == dt.datetime(2026, 12, 4, tzinfo=dt.UTC)
    assert c.delete(f"/api/events/{e['id']}").status_code == 204
    assert c.get(f"/api/events/{e['id']}").status_code == 404


def test_event_validation(make_client):
    c = make_client()
    assert c.post("/api/events", json={"title": "x"}).status_code == 422  # starts_at required
    assert c.post("/api/events", json={"title": "x", "starts_at": "2026-12-03T14:30:00"}).status_code == 422  # no tz
    assert c.post("/api/events", json={"title": "x", "starts_at": "nope"}).status_code == 422
    # all-day must be 00:00 UTC of its date, otherwise the date would shift between timezones
    r = c.post("/api/events", json={"title": "x", "starts_at": "2026-12-03T00:00:00+01:00", "all_day": True})
    assert r.status_code == 422 and "00:00 UTC" in r.json()["detail"]
    e = c.post("/api/events", json={"title": "x", "starts_at": "2026-12-03T10:00:00Z"}).json()
    assert c.patch(f"/api/events/{e['id']}", json={"all_day": True}).status_code == 422  # 10:00 isn't midnight
    assert c.patch(f"/api/events/{e['id']}", json={"starts_at": None}).status_code == 422


def test_validation(make_client):
    c = make_client()
    assert c.post("/api/tasks", json={"title": "   "}).status_code == 422
    assert c.post("/api/tasks", json={"title": "x", "due": "2026-13-40"}).status_code == 422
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
    assert r.json() == {"reply": "pong", "actions": []}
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
    c.post("/api/events", json={"title": "Standup", "starts_at": f"{today}T09:30:00Z"})
    far = today + dt.timedelta(days=40)
    c.post("/api/events", json={"title": "Far away trip", "starts_at": f"{far}T00:00:00Z", "all_day": True})


def _ask(c, text, timezone="UTC"):
    return c.post("/api/chat", json={"messages": [{"role": "user", "content": text}], "timezone": timezone})


def test_chat_tool_loop_reads_only_what_was_asked(make_client):
    today = dt.datetime.now(dt.UTC).date()
    llm = FakeLLM(
        [ToolCall("c1", "list_events", {"from": str(today), "to": str(today)})],  # 1st reply: ask for today's events
        "You have Standup at 09:30.",  # 2nd reply: final answer
    )
    c = make_client(llm=llm)
    _seed(c, today)

    r = _ask(c, "Give me today's events")
    assert r.json() == {"reply": "You have Standup at 09:30.", "actions": []}
    assert len(llm.calls) == 2  # one tool round, then the answer
    assert {t.name for t in llm.tools_seen[0]} == {"list_tasks", "list_events", "count_tasks", "count_events", "create_task", "create_event"}
    assert f"Today is {today:%A %d/%m/%Y}" in llm.calls[0][0].content  # model gets the date, not the data

    second = llm.calls[1]
    assert second[-2].role == "assistant" and second[-2].tool_calls[0].name == "list_events"
    result = second[-1]
    assert (result.role, result.tool_call_id) == ("tool", "c1")
    events = json.loads(result.content)["events"]
    assert events == [{"title": "Standup", "date": str(today), "time": "09:30"}]  # far-away event filtered out
    assert "Pay rent" not in result.content  # tasks weren't read: only the requested tool ran


def test_chat_events_in_users_timezone(make_client):
    # 23:30 UTC on 3 Dec is 00:30 on 4 Dec in Brussels; all-day events keep their date in every timezone.
    llm = FakeLLM([ToolCall("t", "list_events", {"from": "2026-12-04", "to": "2026-12-04"})], "ok")
    c = make_client(llm=llm)
    c.post("/api/events", json={"title": "Late call", "starts_at": "2026-12-03T23:30:00Z"})
    c.post("/api/events", json={"title": "Holiday", "starts_at": "2026-12-04T00:00:00Z", "all_day": True})
    c.post("/api/events", json={"title": "Day before", "starts_at": "2026-12-03T12:00:00Z"})

    _ask(c, "What's on 4 December?", timezone="Europe/Brussels")
    assert "Europe/Brussels" in llm.calls[0][0].content
    events = json.loads(next(m for m in llm.calls[1] if m.role == "tool").content)["events"]
    assert events == [
        {"title": "Late call", "date": "2026-12-04", "time": "00:30"},
        {"title": "Holiday", "date": "2026-12-04", "time": None},
    ]


def test_chat_tools_filters_and_errors(make_client):
    today = dt.datetime.now(dt.UTC).date()
    week_ago, far = str(today - dt.timedelta(days=7)), str(today + dt.timedelta(days=60))
    llm = FakeLLM(
        [
            ToolCall("a", "list_tasks", {"from": week_ago, "to": str(today)}),
            ToolCall("b", "list_tasks", {"from": week_ago, "to": str(today), "status": "all"}),
            ToolCall("c", "delete_everything", {}),  # not a tool we offer
            ToolCall("d", "list_events", {"from": "not-a-date", "to": str(today)}),
            ToolCall("e", "list_tasks", {"user_id": 7}),  # unexpected argument
            ToolCall("f", "list_tasks", None),  # model sent broken JSON
            ToolCall("g", "list_tasks", {"status": "all"}),  # no range: "everything" isn't allowed
            ToolCall("h", "list_events", {}),  # same for events
            ToolCall("i", "list_tasks", {"from": str(today), "to": far}),  # range too long
            ToolCall("j", "list_events", {"from": str(today), "to": far}),
            ToolCall("k", "count_tasks", {}),
            ToolCall("l", "count_tasks", {"from": str(today)}),  # only one bound
        ],
        "done",
    )
    c = make_client(llm=llm)
    _seed(c, today)
    _ask(c, "What's open this week?")

    results = {m.tool_call_id: json.loads(m.content) for m in llm.calls[1] if m.role == "tool"}
    assert [t["title"] for t in results["a"]["tasks"]] == ["Old thing", "Pay rent"]  # open, in range, undated left out
    assert {t["title"] for t in results["b"]["tasks"]} == {"Pay rent", "Old thing", "Already done"}  # never undated
    assert "unknown tool" in results["c"]["error"]
    assert "invalid arguments" in results["d"]["error"]
    assert "unknown argument" in results["e"]["error"]
    assert "not valid JSON" in results["f"]["error"]
    assert "both required" in results["g"]["error"] and "both required" in results["h"]["error"]
    assert "at most 31 days" in results["i"]["error"] and "at most 31 days" in results["j"]["error"]
    assert results["k"] == {"scope": "all", "total": 4, "completed": 1, "open": 3}  # incl. undated, no titles
    assert "both 'from' and 'to', or neither" in results["l"]["error"]


def test_chat_count_tools_with_and_without_range(make_client):
    today = dt.datetime.now(dt.UTC).date()
    week_ago, in_a_week = str(today - dt.timedelta(days=7)), str(today + dt.timedelta(days=7))
    long_ago, far_ahead = str(today - dt.timedelta(days=400)), str(today + dt.timedelta(days=400))
    llm = FakeLLM(
        [
            ToolCall("t_all", "count_tasks", {}),
            ToolCall("t_week", "count_tasks", {"from": week_ago, "to": str(today)}),
            ToolCall("t_long", "count_tasks", {"from": long_ago, "to": far_ahead}),  # counts have no 31-day limit
            ToolCall("e_all", "count_events", {}),
            ToolCall("e_next", "count_events", {"from": str(today + dt.timedelta(days=1)), "to": in_a_week}),
            ToolCall("e_bad", "count_events", {"to": in_a_week}),
        ],
        "ok",
    )
    c = make_client(llm=llm)
    _seed(c, today)  # tasks: Pay rent (today), Old thing (-2d), Someday idea (undated), Already done (today, done)
    yesterday, tomorrow = today - dt.timedelta(days=1), today + dt.timedelta(days=1)
    c.post("/api/events", json={"title": "Yesterday call", "starts_at": f"{yesterday}T12:00:00Z"})
    c.post("/api/events", json={"title": "Tomorrow call", "starts_at": f"{tomorrow}T12:00:00Z"})
    c.post("/api/events", json={"title": "Past holiday", "starts_at": f"{yesterday}T00:00:00Z", "all_day": True})
    # plus from _seed: Standup today 09:30Z, Far away trip all-day in 40 days
    _ask(c, "How many?")
    r = {m.tool_call_id: json.loads(m.content) for m in llm.calls[1] if m.role == "tool"}

    assert r["t_all"] == {"scope": "all", "total": 4, "completed": 1, "open": 3}
    assert r["t_week"] == {"scope": {"from": week_ago, "to": str(today)}, "total": 3, "completed": 1, "open": 2}
    assert r["t_long"]["total"] == 3  # undated tasks never match a range
    assert r["e_all"]["total"] == 5 and r["e_all"]["past"] >= 2  # yesterday's call + holiday (+ Standup if 09:30Z passed)
    assert r["e_all"]["past"] + r["e_all"]["upcoming"] == 5
    assert r["e_next"] == {"scope": {"from": str(tomorrow), "to": in_a_week}, "total": 1, "past": 0, "upcoming": 1}
    assert "both 'from' and 'to', or neither" in r["e_bad"]["error"]


def test_chat_tool_results_are_capped(make_client, monkeypatch):
    from app.application.services import chat_tools

    monkeypatch.setattr(chat_tools, "MAX_RESULTS", 2)
    today = dt.datetime.now(dt.UTC).date()
    llm = FakeLLM(
        [
            ToolCall("t", "list_tasks", {"from": str(today), "to": str(today)}),
            ToolCall("e", "list_events", {"from": str(today), "to": str(today)}),
        ],
        "ok",
    )
    c = make_client(llm=llm)
    for i in range(3):
        c.post("/api/tasks", json={"title": f"Task {i}", "due": str(today)})
        c.post("/api/events", json={"title": f"Event {i}", "starts_at": f"{today}T0{i + 1}:00:00Z"})
    _ask(c, "What's on today?")
    results = {m.tool_call_id: json.loads(m.content) for m in llm.calls[1] if m.role == "tool"}
    assert [t["title"] for t in results["t"]["tasks"]] == ["Task 0", "Task 1"] and results["t"]["truncated"] is True
    assert [e["title"] for e in results["e"]["events"]] == ["Event 0", "Event 1"] and results["e"]["truncated"] is True


def test_chat_stops_after_too_many_tool_rounds(make_client):
    llm = FakeLLM([ToolCall("x", "list_tasks", {})])  # never answers in text
    c = make_client(llm=llm)
    r = c.post("/api/chat", json={"messages": [{"role": "user", "content": "loop forever"}]})
    assert r.status_code == 200 and "couldn't work that out" in r.json()["reply"]
    assert len(llm.calls) == 5  # MAX_TOOL_ROUNDS


def test_event_counts_past_vs_upcoming_boundaries(make_client):
    """Fixed 'now' in Brussels (UTC+1): 2026-12-03 10:00 local = 09:00Z."""
    from zoneinfo import ZoneInfo

    c = make_client()
    for title, starts_at, all_day in [
        ("Earlier today", "2026-12-03T08:59:00Z", False),  # started 1 min before now -> past
        ("Later today", "2026-12-03T09:01:00Z", False),  # starts 1 min after now -> upcoming
        ("All-day today", "2026-12-03T00:00:00Z", True),  # today's all-day event is still upcoming
        ("All-day yesterday", "2026-12-02T00:00:00Z", True),  # -> past
        ("Next week", "2026-12-10T09:00:00Z", False),  # outside the range below
    ]:
        c.post("/api/events", json={"title": title, "starts_at": starts_at, "all_day": all_day})
    svc, now, tz = c.app.state.event_service, dt.datetime(2026, 12, 3, 9, 0, tzinfo=dt.UTC), ZoneInfo("Europe/Brussels")

    everything = svc.counts(tz, now=now)
    assert (everything.total, everything.past, everything.upcoming) == (5, 2, 3)
    this_week = svc.counts(tz, dt.date(2026, 12, 2), dt.date(2026, 12, 3), now=now)
    assert (this_week.total, this_week.past, this_week.upcoming) == (4, 2, 2)


def test_chat_rate_limit(make_client):
    c = make_client(llm=FakeLLM("hi"), chat_rate_limit=2)
    assert [_ask(c, "one").status_code, _ask(c, "two").status_code] == [200, 200]
    r = _ask(c, "three")
    assert r.status_code == 429 and "too quickly" in r.json()["detail"]
    assert 1 <= int(r.headers["Retry-After"]) <= 60
    assert c.get("/api/tasks").status_code == 200  # only the chat is limited


def test_rate_limiter_window():
    from app.api.rate_limit import RateLimiter

    now = [0.0]
    limiter = RateLimiter(limit=2, window=60, clock=lambda: now[0])
    assert limiter.hit("a") is None and limiter.hit("a") is None
    assert limiter.hit("a") == 60  # full: next slot in 60s
    assert limiter.hit("b") is None  # other clients are counted separately
    now[0] = 60.0  # the first two hits have left the window
    assert limiter.hit("a") is None


def test_litellm_client_sends_max_tokens_and_retries(monkeypatch):
    from types import SimpleNamespace

    from app.domain.llm import ChatMessage
    from app.infrastructure import litellm_client
    from app.main import default_llm

    seen = {}

    def fake_completion(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="hi", tool_calls=None))])

    monkeypatch.setattr(litellm_client.litellm, "completion", fake_completion)
    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.delenv("LLM_MAX_TOKENS", raising=False)
    assert default_llm().complete([ChatMessage("user", "x")]).text == "hi"
    assert (seen["max_tokens"], seen["num_retries"]) == (2048, 2)  # defaults

    monkeypatch.setenv("LLM_MAX_TOKENS", "500")
    default_llm().complete([ChatMessage("user", "x")])
    assert seen["max_tokens"] == 500


def test_bad_limit_settings_fail_at_startup(monkeypatch):
    import pytest

    from app.main import default_llm

    monkeypatch.setenv("LLM_MODEL", "claude-haiku-5-5")
    for bad in ("0", "-5", "lots"):
        monkeypatch.setenv("LLM_MAX_TOKENS", bad)
        with pytest.raises(RuntimeError, match="LLM_MAX_TOKENS"):
            default_llm()


def test_chat_creates_task_and_events(make_client):
    llm = FakeLLM(
        [
            ToolCall("t", "create_task", {"title": "  Buy milk ", "due": "2026-12-05"}),
            ToolCall("e", "create_event", {"title": "Dentist", "date": "2026-12-03", "time": "14:30"}),
            ToolCall("a", "create_event", {"title": "Holiday", "date": "2026-12-08"}),  # no time -> all day
        ],
        "Added them.",
    )
    c = make_client(llm=llm)
    r = _ask(c, "Add milk for Saturday, dentist Thursday 14:30 and a holiday on the 8th", timezone="Europe/Brussels")
    assert r.json() == {
        "reply": "Added them.",
        "actions": [
            {"type": "task_created", "title": "Buy milk", "date": "2026-12-05", "time": None},
            {"type": "event_created", "title": "Dentist", "date": "2026-12-03", "time": "14:30"},
            {"type": "event_created", "title": "Holiday", "date": "2026-12-08", "time": None},
        ],
    }
    # Really stored, through the same services as the API: 14:30 Brussels (UTC+1) = 13:30 UTC.
    assert [(t["title"], t["due"]) for t in c.get("/api/tasks").json()] == [("Buy milk", "2026-12-05")]
    events = {e["title"]: e for e in c.get("/api/events").json()}
    assert _utc(events["Dentist"]["starts_at"]) == dt.datetime(2026, 12, 3, 13, 30, tzinfo=dt.UTC)
    assert events["Dentist"]["all_day"] is False
    assert _utc(events["Holiday"]["starts_at"]) == dt.datetime(2026, 12, 8, tzinfo=dt.UTC) and events["Holiday"]["all_day"]
    results = {m.tool_call_id: json.loads(m.content) for m in llm.calls[1] if m.role == "tool"}
    assert results["e"] == {"created_event": {"title": "Dentist", "date": "2026-12-03", "time": "14:30"}}


def test_chat_create_validation(make_client):
    llm = FakeLLM(
        [
            ToolCall("a", "create_task", {"title": "   "}),
            ToolCall("b", "create_task", {"title": "x" * 501}),
            ToolCall("c", "create_task", {"title": "ok", "due": "2026-13-01"}),
            ToolCall("d", "create_task", {"title": "ok", "done": True}),  # can't create completed tasks
            ToolCall("e", "create_event", {"title": "No date"}),
            ToolCall("f", "create_event", {"title": "Bad time", "date": "2026-12-03", "time": "25:00"}),
            ToolCall("g", "create_event", {"title": "Bad time", "date": "2026-12-03", "time": "2pm"}),
        ],
        "ok",
    )
    c = make_client(llm=llm)
    r = _ask(c, "add stuff")
    assert r.json()["actions"] == []  # nothing was created
    results = {m.tool_call_id: json.loads(m.content)["error"] for m in llm.calls[1] if m.role == "tool"}
    assert "'title' is required" in results["a"] and "at most 500" in results["b"]
    assert "invalid arguments" in results["c"] and "unknown argument" in results["d"]
    assert "'date' is required" in results["e"]
    assert "HH:MM" in results["f"] and "HH:MM" in results["g"]
    assert c.get("/api/tasks").json() == [] and c.get("/api/events").json() == []


def test_chat_write_cap_per_message(make_client):
    calls = [ToolCall(f"c{i}", "create_task", {"title": f"Task {i}"}) for i in range(7)]
    llm = FakeLLM(calls, "done")
    c = make_client(llm=llm)
    r = _ask(c, "add seven tasks")
    assert len(r.json()["actions"]) == 5  # MAX_WRITES_PER_MESSAGE
    assert len(c.get("/api/tasks").json()) == 5
    errors = [json.loads(m.content) for m in llm.calls[1] if m.role == "tool" and "error" in m.content]
    assert len(errors) == 2 and "at most 5 additions" in errors[0]["error"]
