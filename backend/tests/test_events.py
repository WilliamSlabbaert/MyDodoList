"""Event endpoints and EventService rules. Run from backend/: python -m pytest."""
import datetime as dt
from zoneinfo import ZoneInfo

from helpers import as_utc


def test_event_crud(make_client):
    c = make_client()
    # Sent with a +01:00 offset, stored and returned as the same instant in UTC.
    e = c.post("/api/events", json={"title": "Dentist", "starts_at": "2026-12-03T14:30:00+01:00"}).json()
    assert as_utc(e["starts_at"]) == dt.datetime(2026, 12, 3, 13, 30, tzinfo=dt.UTC) and e["all_day"] is False
    c.post("/api/events", json={"title": "All-day offsite", "starts_at": "2026-12-03T00:00:00Z", "all_day": True})
    assert [x["title"] for x in c.get("/api/events").json()] == ["All-day offsite", "Dentist"]  # by start instant
    moved = c.patch(f"/api/events/{e['id']}", json={"starts_at": "2026-12-04T00:00:00Z", "all_day": True}).json()
    assert moved["all_day"] is True and as_utc(moved["starts_at"]) == dt.datetime(2026, 12, 4, tzinfo=dt.UTC)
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


def test_event_counts_past_vs_upcoming_boundaries(make_client):
    """Fixed 'now' in Brussels (UTC+1): 2026-12-03 10:00 local = 09:00Z."""
    c = make_client()
    for title, starts_at, all_day in [
        ("Earlier today", "2026-12-03T08:59:00Z", False),  # started 1 min before now -> past
        ("Later today", "2026-12-03T09:01:00Z", False),  # starts 1 min after now -> upcoming
        ("All-day today", "2026-12-03T00:00:00Z", True),  # today's all-day event is still upcoming
        ("All-day yesterday", "2026-12-02T00:00:00Z", True),  # -> past
        ("Next week", "2026-12-10T09:00:00Z", False),  # outside the range below
    ]:
        c.post("/api/events", json={"title": title, "starts_at": starts_at, "all_day": all_day})
    service = c.app.state.event_service
    now, tz = dt.datetime(2026, 12, 3, 9, 0, tzinfo=dt.UTC), ZoneInfo("Europe/Brussels")

    everything = service.counts(tz, now=now)
    this_week = service.counts(tz, dt.date(2026, 12, 2), dt.date(2026, 12, 3), now=now)

    assert (everything.total, everything.past, everything.upcoming) == (5, 2, 3)
    assert (this_week.total, this_week.past, this_week.upcoming) == (4, 2, 2)


def test_event_location_is_optional(make_client):
    c = make_client()
    e = c.post("/api/events", json={"title": "Lunch", "starts_at": "2026-12-03T12:00:00Z", "location": " Café Nord "}).json()
    assert e["location"] == "Café Nord"  # trimmed

    assert c.patch(f"/api/events/{e['id']}", json={"location": None}).json()["location"] is None  # null clears it
    assert c.post("/api/events", json={"title": "x", "starts_at": "2026-12-03T12:00:00Z"}).json()["location"] is None
    too_long = {"title": "x", "starts_at": "2026-12-03T12:00:00Z", "location": "x" * 201}
    assert c.post("/api/events", json=too_long).status_code == 422
