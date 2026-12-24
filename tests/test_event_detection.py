"""Synthetic capture sequences and coverage of the existing selection."""

from datetime import datetime, timedelta, UTC
import sqlite3

from src.event_detection import capture_time, detect_events
from src.review_data import event_metrics, event_statuses
from src.db import init_db, store_event_memberships, clear_rule_candidates
from src.selection import select_top_scored_assets


def test_capture_fields_and_fallbacks():
    assert capture_time({"createdAt": "2026-04-04T15:00:00Z"}, {}) is None
    assert capture_time({"localDateTime": "2026-01-02"}, {}) is None
    assert capture_time(
        {"fileCreatedAt": "2026-01-02T03:00:00Z"},
        {"exifInfo": {"dateTimeOriginal": "2026:01:02 05:00:00"}},
    ) == datetime(2026, 1, 2, 5)
    assert capture_time(
        {"fileCreatedAt": "2026-01-02T03:00:00Z"},
        {"exif": {"dateTimeOriginal": "broken"}},
    ) == datetime(2026, 1, 2, 3, tzinfo=UTC)


def test_midnight_offsets_unknown_and_order():
    raw = {
        "a": "2026-04-04T23:55:00Z",
        "b": "2026-04-05T02:05:00+02:00",
        "c": "2026-04-05T01:35:01Z",
        "d": "2026-04-05T00:05:00",
        "e": None,
    }
    times = {
        key: capture_time({}, {"dateTimeOriginal": value}) for key, value in raw.items()
    }
    expected = {"a": 1, "b": 1, "c": 2, "d": 3, "e": None}
    assert (
        detect_events(times) == detect_events(dict(reversed(times.items()))) == expected
    )
    assert detect_events({}) == {}


def test_gap_and_span_boundaries():
    start = datetime(2026, 5, 1)
    times = {str(i): start + timedelta(minutes=i) for i in [0, 90, 180, 270, 360, 361]}
    assert list(detect_events(times).values()) == [1, 1, 1, 1, 1, 2]


def test_coverage_counts_scored_events_and_local_picks(tmp_path):
    with sqlite3.connect(":memory:") as legacy:
        assert event_statuses(legacy) == {}
    conn = init_db(tmp_path / "events.db")
    groups = {"a": 1, "b": 1, "c": 2, "d": None, "e": None}
    conn.executemany("INSERT INTO assets(asset_id) VALUES (?)", [(k,) for k in groups])
    picks = select_top_scored_assets(
        [("a", 90), ("b", 89), ("c", 50), ("d", 85), ("e", 40)], 3
    )
    store_event_memberships(conn, "week", groups, picks)
    store_event_memberships(conn, "month", {"c": 1}, ["c"])
    assert event_metrics(conn.cursor(), "week") == {
        "Events": 2,
        "Events in local picks": 1,
        "Most picks from one event": 2,
        "Unassigned": 2,
        "Unassigned picks": 1,
    }
    clear_rule_candidates(conn, "week")
    assert not any(event_metrics(conn.cursor(), "week").values())
    assert event_statuses(conn) == {("c", "month"): {"event": 1, "picked": True}}
    conn.close()
