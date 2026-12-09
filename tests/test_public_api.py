from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from basketball_sim.runtime.api_v1 import (
    _fixture_dto,
    _fixture_filters,
    _world,
    handle_v1,
)
from basketball_sim.runtime.event_stream import (
    WORLD_ID,
    ConnectionLimitError,
    EventHub,
    _public_event,
    _world_activity_message,
)


class _Handler:
    headers: dict[str, str] = {}

    def __init__(self) -> None:
        self.response: tuple[int, object] | None = None

    def send_json(
        self, status: int, payload: object, headers: dict[str, str] | None = None
    ) -> None:
        self.response = (status, payload)

    def stream_match(self, match_id: str, query: dict[str, list[str]]) -> None:
        raise AssertionError("stream route was not expected")

    def stream_world(self, query: dict[str, list[str]]) -> None:
        raise AssertionError("stream route was not expected")


def test_v1_validation_errors_use_the_stable_error_envelope() -> None:
    handler = _Handler()

    handled = handle_v1(handler, "/api/v1/standings", {"conference": ["north"]})

    assert handled
    assert handler.response == (
        400,
        {
            "error": {
                "code": "invalid_parameter",
                "message": "conference must be east or west",
            }
        },
    )


def test_fixture_response_includes_its_virtual_competition_round() -> None:
    row: list[Any] = [None] * 23
    row[0:5] = [
        "fixture-1",
        "season-1",
        "regular_season",
        "scheduled",
        datetime(2026, 12, 9, tzinfo=UTC),
    ]
    row[5:13] = [
        "home",
        "Home Team",
        "HOM",
        None,
        "away",
        "Away Team",
        "AWY",
        None,
    ]
    row[22] = 7

    fixture = _fixture_dto(tuple(row))

    assert fixture["round_number"] == 7


def test_fixture_filters_support_virtual_rounds() -> None:
    clauses, params = _fixture_filters({"round_number": ["3"]})

    assert "f.round_number=%s" in clauses
    assert 3 in params


def test_world_response_includes_current_round_state(monkeypatch: pytest.MonkeyPatch) -> None:
    activated_at = datetime(2026, 12, 9, 14, 59, tzinfo=UTC)

    class Cursor:
        query = ""

        def __enter__(self) -> Cursor:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def execute(self, query: str, params: tuple[object, ...]) -> None:
            self.query = query

        def fetchone(self) -> tuple[object, ...]:
            if "FROM worlds" in self.query:
                return (WORLD_ID, "running", activated_at, activated_at, 15, 1182, 34, 0)
            if "SELECT season_id" in self.query:
                return ("season-1",)
            if "SELECT round_number,status,activated_at" in self.query:
                return (3, "active", activated_at, None, None)
            if "SELECT count(*)," in self.query:
                return (82, 2)
            raise AssertionError(f"Unexpected query: {self.query}")

    class Connection:
        def __enter__(self) -> Connection:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def cursor(self) -> Cursor:
            return Cursor()

    monkeypatch.setattr("basketball_sim.runtime.api_v1.connect", Connection)
    handler = _Handler()

    _world(handler)

    assert handler.response is not None
    status, payload = handler.response
    assert status == 200
    assert isinstance(payload, dict)
    assert payload["current_round"] == {
        "round_number": 3,
        "status": "active",
        "activated_at": activated_at,
        "completed_at": None,
        "break_ends_at": None,
    }
    assert payload["round_count"] == 82
    assert payload["last_completed_round_number"] == 2


def test_public_event_dto_omits_internal_spatial_and_possession_details() -> None:
    event = _public_event((
        3,
        "stable-event-id",
        "SHOT_MADE",
        1,
        701,
        "home",
        "player-1",
        3,
        {
            "zone": "three_point",
            "shot_value": 3,
            "x": 42.0,
            "y": 17.0,
            "defender_id": "player-2",
            "possession_id": "internal-possession",
            "incoming_fatigue": 9.0,
        },
    ))

    assert event["event_id"] == "stable-event-id"
    assert event["sequence"] == 3
    assert event["details"] == {"zone": "three_point", "shot_value": 3}


def test_world_activity_sse_message_exposes_match_id_at_the_top_level() -> None:
    occurred_at = datetime(2026, 12, 9, tzinfo=UTC)

    activity = _world_activity_message(
        12,
        "score.changed",
        "match-1",
        "event-1",
        7,
        occurred_at,
        {"match_id": "match-1"},
    )

    assert activity["match_id"] == "match-1"
    assert activity["event_id"] == "event-1"
    assert activity["match_sequence"] == 7
    assert activity["occurred_at"] == occurred_at.isoformat()


def test_full_subscriber_queue_closes_slow_client_without_blocking_publisher() -> None:
    hub = EventHub()
    hub.queue_size = 1
    subscriber = hub.subscribe("match", "match-1", "127.0.0.1", 0)
    first_projection: dict[str, Any] = {"event_sequence": 1}
    second_projection: dict[str, Any] = {"event_sequence": 2}

    hub.publish_match("match-1", [{"sequence": 1}], first_projection)
    hub.publish_match("match-1", [{"sequence": 2}], second_projection)

    assert subscriber.closed.is_set()
    assert subscriber.queue.qsize() == 1
    hub.unsubscribe(subscriber)


def test_sse_connection_budget_is_enforced_and_released() -> None:
    hub = EventHub()
    hub.max_connections = 1
    subscriber = hub.subscribe("world", WORLD_ID, "192.0.2.1", 0)

    with pytest.raises(ConnectionLimitError):
        hub.subscribe("world", WORLD_ID, "192.0.2.2", 0)

    hub.unsubscribe(subscriber)
    second = hub.subscribe("world", WORLD_ID, "192.0.2.2", 0)
    hub.unsubscribe(second)
