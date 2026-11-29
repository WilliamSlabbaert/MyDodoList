"""Dodo reads an event's attached files: list_events shows which events have files, read_event_files returns their text.
The model is faked (FakeLLM), so no provider is called. Run from backend/: python -m pytest."""
from helpers import FakeLLM, ask, make_pdf, tool_results

from app.application.services import chat_tools as search_tools
from app.application.services import event_file_service
from app.domain.llm import ToolCall

INVITE = b"# Team dinner\n\nThe dinner starts at 9pm at Luigi's. Dress code: casual."


def _event_with_files(client, files: list[tuple[str, bytes]], title: str = "Team dinner") -> int:
    event_id = client.post("/api/events", json={"title": title, "starts_at": "2026-12-03T19:00:00Z"}).json()["id"]
    for name, data in files:
        client.post(f"/api/events/{event_id}/attachments", files={"file": (name, data)})
    return event_id


def test_list_events_shows_ids_and_file_names(make_client):
    llm = FakeLLM([ToolCall("t", "list_events", {"from": "2026-12-03", "to": "2026-12-03"})], "ok")
    c = make_client(llm=llm)
    dinner = _event_with_files(c, [("invite.md", INVITE), ("map.png", b"\x89PNG")])
    plain = _event_with_files(c, [], title="Standup")

    ask(c, "What's on 3 December?")

    events = {e["id"]: e for e in tool_results(llm)["t"]["events"]}
    assert events[dinner]["files"] == ["invite.md", "map.png"]
    assert "files" not in events[plain]  # left out when there are none (fewer tokens)


def test_dodo_reads_the_event_files_and_answers_from_them(make_client):
    c = make_client()
    dinner = _event_with_files(
        c, [("invite.md", INVITE), ("agenda.pdf", make_pdf("Toast at 21:30.", "Dessert at 22:00.")), ("map.png", b"\x89PNG")]
    )
    llm = FakeLLM([ToolCall("r", "read_event_files", {"event_id": dinner})], "It starts at 21:00 (invite.md).")
    c.app.state.chat_service.llm = llm

    r = ask(c, "What time does the team dinner start?")

    assert r.json()["reply"] == "It starts at 21:00 (invite.md)."
    result = tool_results(llm)["r"]
    assert result["event"] == "Team dinner"
    invite, agenda, photo = result["files"]
    assert invite == {"filename": "invite.md", "type": "text/markdown", "text": INVITE.decode()}
    assert agenda["text"] == "[Page 1]\nToast at 21:30.\n\n[Page 2]\nDessert at 22:00."  # pages labelled for citing
    assert "text" not in photo and "unsupported file type '.png'" in photo["note"]


def test_reading_works_without_file_search(make_client, monkeypatch):
    # Text comes from the stored files, not the search chunks, so it works with EMBEDDING_MODEL unset.
    monkeypatch.setenv("EMBEDDING_MODEL", "")
    c = make_client(embedder=None)
    dinner = _event_with_files(c, [("invite.md", INVITE)])

    files = c.app.state.chat_service.tools.files.read(dinner)

    assert [f.text for f in files] == [INVITE.decode()]


def test_files_share_one_size_budget(make_client, monkeypatch):
    monkeypatch.setattr(event_file_service, "MAX_EVENT_FILES_CHARS", 30)
    c = make_client()
    dinner = _event_with_files(c, [("a.txt", b"A" * 20), ("b.txt", b"B" * 20), ("c.txt", b"C" * 20)])

    a, b, c_file = c.app.state.chat_service.tools.files.read(dinner)

    assert (a.text, a.note) == ("A" * 20, None)
    assert b.text == "B" * 10 and "only the first part" in b.note  # 10 characters of budget were left
    assert c_file.text is None and "used up the space" in c_file.note


def test_bad_or_unknown_event_ids_give_dodo_an_error_not_a_crash(make_client):
    llm = FakeLLM(
        [
            ToolCall("missing", "read_event_files", {"event_id": 999999}),
            ToolCall("text", "read_event_files", {"event_id": "dinner"}),
            ToolCall("extra", "read_event_files", {"event_id": 1, "all": True}),
        ],
        "ok",
    )
    c = make_client(llm=llm)

    r = ask(c, "Read the dinner files")

    assert r.status_code == 200
    results = tool_results(llm)
    assert "not found" in results["missing"]["error"]
    assert "whole number" in results["text"]["error"]
    assert "unknown argument" in results["extra"]["error"]


def test_search_files_turns_the_question_into_a_vector_and_finds_the_passage(make_client):
    c = make_client()
    dinner = _event_with_files(c, [("invite.md", INVITE)])
    _event_with_files(c, [("agenda.pdf", make_pdf("Keynote at nine in hall A."))], title="Conference")
    llm = FakeLLM([ToolCall("s", "search_files", {"query": "dinner starts Luigi"})], "21:00, per invite.md.")
    c.app.state.chat_service.llm = llm

    ask(c, "Which of my files mentions Luigi's?")

    best = tool_results(llm)["s"]["results"][0]
    assert (best["filename"], best["event"], best["event_id"]) == ("invite.md", "Team dinner", dinner)
    assert "starts at 9pm at Luigi's" in best["text"] and best["score"] >= search_tools.MIN_SEARCH_SCORE


def test_search_files_drops_weak_matches_and_can_stay_in_one_event(make_client):
    c = make_client()
    dinner = _event_with_files(c, [("invite.md", INVITE)])
    conference = _event_with_files(c, [("agenda.pdf", make_pdf("Keynote at nine in hall A."))], title="Conference")
    llm = FakeLLM(
        [
            ToolCall("unrelated", "search_files", {"query": "quarterly tax return"}),
            ToolCall("scoped", "search_files", {"query": "dinner starts Luigi", "event_id": conference}),
        ],
        "ok",
    )
    c.app.state.chat_service.llm = llm

    ask(c, "Search my files")

    results = tool_results(llm)
    assert results["unrelated"] == {"results": [], "note": "nothing in the files matched well enough"}
    assert all(r["event_id"] == conference for r in results["scoped"]["results"])  # never the dinner's invite
    assert dinner != conference


def test_search_files_says_when_search_is_off(make_client, monkeypatch):
    monkeypatch.setenv("EMBEDDING_MODEL", "")
    llm = FakeLLM([ToolCall("s", "search_files", {"query": "dinner"})], "ok")
    c = make_client(llm=llm, embedder=None)

    ask(c, "Search my files for dinner")

    assert "file search is off" in tool_results(llm)["s"]["error"]
