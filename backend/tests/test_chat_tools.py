"""What each chat tool returns or creates, driven through the chat endpoint with a scripted FakeLLM.
Each test scripts one round of tool calls, then reads the results the model was sent back."""
import datetime as dt

from helpers import FakeLLM, as_utc, ask, seed_tasks_and_events, tool_results

from app.application.services import chat_tools
from app.domain.llm import ToolCall


def test_chat_events_in_users_timezone(make_client):
    # 23:30 UTC on 3 Dec is 00:30 on 4 Dec in Brussels; all-day events keep their date in every timezone.
    llm = FakeLLM([ToolCall("t", "list_events", {"from": "2026-12-04", "to": "2026-12-04"})], "ok")
    c = make_client(llm=llm)
    late = c.post("/api/events", json={"title": "Late call", "starts_at": "2026-12-03T23:30:00Z"}).json()["id"]
    holiday = c.post("/api/events", json={"title": "Holiday", "starts_at": "2026-12-04T00:00:00Z", "all_day": True})
    c.post("/api/events", json={"title": "Day before", "starts_at": "2026-12-03T12:00:00Z"})

    ask(c, "What's on 4 December?", timezone="Europe/Brussels")

    assert "Europe/Brussels" in llm.calls[0][0].content
    assert tool_results(llm)["t"]["events"] == [
        {"id": late, "title": "Late call", "date": "2026-12-04", "time": "00:30"},
        {"id": holiday.json()["id"], "title": "Holiday", "date": "2026-12-04", "time": None},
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
    seed_tasks_and_events(c, today)

    ask(c, "What's open this week?")
    results = tool_results(llm)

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
    yesterday, tomorrow = today - dt.timedelta(days=1), today + dt.timedelta(days=1)
    week_ago, in_a_week = str(today - dt.timedelta(days=7)), str(today + dt.timedelta(days=7))
    long_ago, far_ahead = str(today - dt.timedelta(days=400)), str(today + dt.timedelta(days=400))
    llm = FakeLLM(
        [
            ToolCall("t_all", "count_tasks", {}),
            ToolCall("t_week", "count_tasks", {"from": week_ago, "to": str(today)}),
            ToolCall("t_long", "count_tasks", {"from": long_ago, "to": far_ahead}),  # counts have no 31-day limit
            ToolCall("e_all", "count_events", {}),
            ToolCall("e_next", "count_events", {"from": str(tomorrow), "to": in_a_week}),
            ToolCall("e_bad", "count_events", {"to": in_a_week}),
        ],
        "ok",
    )
    c = make_client(llm=llm)
    seed_tasks_and_events(c, today)  # 4 tasks (1 undated, 1 done) and 2 events (Standup today, trip in 40 days)
    c.post("/api/events", json={"title": "Yesterday call", "starts_at": f"{yesterday}T12:00:00Z"})
    c.post("/api/events", json={"title": "Tomorrow call", "starts_at": f"{tomorrow}T12:00:00Z"})
    c.post("/api/events", json={"title": "Past holiday", "starts_at": f"{yesterday}T00:00:00Z", "all_day": True})

    ask(c, "How many?")
    r = tool_results(llm)

    assert r["t_all"] == {"scope": "all", "total": 4, "completed": 1, "open": 3}
    assert r["t_week"] == {"scope": {"from": week_ago, "to": str(today)}, "total": 3, "completed": 1, "open": 2}
    assert r["t_long"]["total"] == 3  # undated tasks never match a range
    assert r["e_all"]["total"] == 5 and r["e_all"]["past"] >= 2  # yesterday's call + holiday (+ Standup if 09:30Z passed)
    assert r["e_all"]["past"] + r["e_all"]["upcoming"] == 5
    assert r["e_next"] == {"scope": {"from": str(tomorrow), "to": in_a_week}, "total": 1, "past": 0, "upcoming": 1}
    assert "both 'from' and 'to', or neither" in r["e_bad"]["error"]


def test_chat_tool_results_are_capped(make_client, monkeypatch):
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

    ask(c, "What's on today?")
    results = tool_results(llm)

    assert [t["title"] for t in results["t"]["tasks"]] == ["Task 0", "Task 1"] and results["t"]["truncated"] is True
    assert [e["title"] for e in results["e"]["events"]] == ["Event 0", "Event 1"] and results["e"]["truncated"] is True


def test_chat_creates_task_and_events(make_client):
    llm = FakeLLM(
        [
            ToolCall("t", "create_task", {"title": "  Buy milk ", "due": "2026-12-05"}),
            ToolCall(
                "e", "create_event", {"title": "Dentist", "date": "2026-12-03", "time": "14:30", "location": " Main St 5 "}
            ),
            ToolCall("a", "create_event", {"title": "Holiday", "date": "2026-12-08"}),  # no time -> all day
        ],
        "Added them.",
    )
    c = make_client(llm=llm)

    r = ask(c, "Add milk for Saturday, dentist Thursday 14:30 and a holiday on the 8th", timezone="Europe/Brussels")

    assert r.json() == {
        "reply": "Added them.",
        "actions": [
            {"type": "task_created", "title": "Buy milk", "date": "2026-12-05", "time": None},
            {"type": "event_created", "title": "Dentist", "date": "2026-12-03", "time": "14:30"},
            {"type": "event_created", "title": "Holiday", "date": "2026-12-08", "time": None},
        ],
        "files": [],
    }
    # Really stored, through the same services as the API: 14:30 Brussels (UTC+1) = 13:30 UTC.
    assert [(t["title"], t["due"]) for t in c.get("/api/tasks").json()] == [("Buy milk", "2026-12-05")]
    events = {e["title"]: e for e in c.get("/api/events").json()}
    assert as_utc(events["Dentist"]["starts_at"]) == dt.datetime(2026, 12, 3, 13, 30, tzinfo=dt.UTC)
    assert events["Dentist"]["all_day"] is False
    assert as_utc(events["Holiday"]["starts_at"]) == dt.datetime(2026, 12, 8, tzinfo=dt.UTC)
    assert events["Holiday"]["all_day"]
    assert (events["Dentist"]["location"], events["Holiday"]["location"]) == ("Main St 5", None)
    assert tool_results(llm)["e"] == {
        "created_event": {"title": "Dentist", "date": "2026-12-03", "time": "14:30", "location": "Main St 5"}
    }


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

    r = ask(c, "add stuff")
    errors = {call_id: result["error"] for call_id, result in tool_results(llm).items()}

    assert r.json()["actions"] == []  # nothing was created
    assert "'title' is required" in errors["a"] and "at most 500" in errors["b"]
    assert "invalid arguments" in errors["c"] and "unknown argument" in errors["d"]
    assert "'date' is required" in errors["e"]
    assert "HH:MM" in errors["f"] and "HH:MM" in errors["g"]
    assert c.get("/api/tasks").json() == [] and c.get("/api/events").json() == []
