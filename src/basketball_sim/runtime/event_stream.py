"""Shared PostgreSQL notification listener and bounded SSE subscriber fan-out."""

from __future__ import annotations

import json
import logging
import math
import os
import queue
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import psycopg

from basketball_sim.runtime.database import connect, database_url

LOGGER = logging.getLogger(__name__)
WORLD_ID = os.environ.get("BASKETBALL_SIM_WORLD_ID", "fictional-nba-world-1")
CHANNEL = "basketball_match_events"
MAX_EVENT_BATCH = 50
ACTIVITY_TYPES = {
    "GAME_STARTED": "match.started",
    "PERIOD_STARTED": "period.started",
    "PERIOD_ENDED": "period.ended",
    "OVERTIME_STARTED": "overtime.started",
    "SHOT_MADE": "score.changed",
    "FREE_THROW_MADE": "score.changed",
    "FOUL_CALLED": "foul.called",
    "PLAYER_FOULED_OUT": "player.disqualified",
    "SUBSTITUTION": "substitution",
    "TURNOVER": "turnover",
    "GAME_FINAL": "match.finished",
}
PUBLIC_DETAIL_KEYS = frozenset({
    "action",
    "attempt",
    "attempts",
    "assisted_shooter_id",
    "contest_level",
    "distance_feet",
    "foul_type",
    "missed_shot_value",
    "outgoing_player_id",
    "period_kind",
    "personal_fouls",
    "reason",
    "receiver_id",
    "rebound_type",
    "shot_value",
    "shooter_id",
    "turnover_type",
    "zone",
})


def _positive_env(name: str, default: int, maximum: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if not 1 <= value <= maximum:
        raise ValueError(f"{name} must be between 1 and {maximum}")
    return value


def _public_event(row: tuple[Any, ...]) -> dict[str, object]:
    details = row[8] if isinstance(row[8], dict) else {}
    safe_details = {
        key: value
        for key, value in details.items()
        if key in PUBLIC_DETAIL_KEYS
        and (
            value is None
            or isinstance(value, (str, int, float, bool))
            and (not isinstance(value, float) or math.isfinite(value))
        )
    }
    return {
        "event_id": row[1],
        "sequence": row[0],
        "event_type": row[2],
        "period": row[3],
        "game_clock_remaining_seconds": row[4],
        "team_id": row[5],
        "player_id": row[6],
        "points": row[7],
        "details": safe_details,
    }


def _world_activity_message(
    activity_id: int,
    activity_type: str,
    match_id: str,
    event_id: str,
    match_sequence: int,
    occurred_at: datetime,
    payload: dict[str, object],
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "id": activity_id,
        "type": activity_type,
        "match_id": match_id,
        "event_id": event_id,
        "match_sequence": match_sequence,
        "occurred_at": occurred_at.isoformat(),
        "payload": payload,
    }


@dataclass(eq=False, slots=True)
class Subscriber:
    kind: str
    key: str
    client_ip: str
    cursor: int
    queue: queue.Queue[dict[str, object]] = field(default_factory=queue.Queue)
    closed: threading.Event = field(default_factory=threading.Event)


class EventHub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[tuple[str, str], set[Subscriber]] = {}
        self.max_connections = _positive_env(
            "BASKETBALL_SIM_SSE_MAX_CONNECTIONS", 50, 500
        )
        self.max_connections_per_ip = _positive_env(
            "BASKETBALL_SIM_SSE_MAX_CONNECTIONS_PER_IP", 4, 50
        )
        self.queue_size = _positive_env("BASKETBALL_SIM_SSE_QUEUE_SIZE", 64, 4096)
        self.listener_connected = False
        self.listener_last_error: str | None = None
        self.last_notification_at: datetime | None = None
        self.last_event_at: datetime | None = None
        self.last_delivery_lag_ms: int | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        database_url()
        self._thread = threading.Thread(
            target=self._listen_forever,
            name="basketball-sim-event-listener",
            daemon=True,
        )
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        with self._lock:
            self.listener_connected = False
            subscribers = [
                subscriber
                for group in self._subscribers.values()
                for subscriber in group
            ]
        for subscriber in subscribers:
            subscriber.closed.set()

    def subscribe(
        self,
        kind: str,
        key: str,
        client_ip: str,
        cursor: int,
    ) -> Subscriber:
        subscriber = Subscriber(kind, key, client_ip, cursor)
        subscriber.queue = queue.Queue(maxsize=self.queue_size)
        with self._lock:
            all_subscribers = [
                item for group in self._subscribers.values() for item in group
            ]
            if len(all_subscribers) >= self.max_connections:
                raise ConnectionLimitError
            if sum(item.client_ip == client_ip for item in all_subscribers) >= (
                self.max_connections_per_ip
            ):
                raise ConnectionLimitError
            self._subscribers.setdefault((kind, key), set()).add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: Subscriber) -> None:
        subscriber.closed.set()
        with self._lock:
            key = (subscriber.kind, subscriber.key)
            group = self._subscribers.get(key)
            if group is None:
                return
            group.discard(subscriber)
            if not group:
                self._subscribers.pop(key, None)

    def publish_match(
        self,
        match_id: str,
        events: list[dict[str, object]],
        projection: dict[str, object],
    ) -> None:
        if not events:
            return
        envelope: dict[str, object] = {
            "schema_version": 1,
            "match_id": match_id,
            "events": events,
            "match_state": projection,
            "box_score_version": projection["event_sequence"],
        }
        self._broadcast("match", match_id, envelope)

    def publish_world(self, activity: dict[str, object]) -> None:
        self._broadcast("world", WORLD_ID, activity)

    def _broadcast(self, kind: str, key: str, message: dict[str, object]) -> None:
        with self._lock:
            subscribers = tuple(self._subscribers.get((kind, key), ()))
        for subscriber in subscribers:
            if subscriber.closed.is_set():
                continue
            if kind == "world":
                cursor_value = message.get("id")
            else:
                match_state = message.get("match_state")
                cursor_value = (
                    match_state.get("event_sequence")
                    if isinstance(match_state, dict)
                    else None
                )
            if isinstance(cursor_value, int) and cursor_value <= subscriber.cursor:
                continue
            try:
                subscriber.queue.put_nowait(message)
            except queue.Full:
                subscriber.closed.set()

    def stats(self) -> dict[str, object]:
        with self._lock:
            subscribers = [
                item for group in self._subscribers.values() for item in group
            ]
        lag = self.last_delivery_lag_ms
        return {
            "listener_connected": self.listener_connected,
            "listener_last_error": self.listener_last_error,
            "last_notification_at": self.last_notification_at.isoformat()
            if self.last_notification_at
            else None,
            "open_connections": len(subscribers),
            "queued_messages": sum(item.queue.qsize() for item in subscribers),
            "last_event_at": self.last_event_at.isoformat() if self.last_event_at else None,
            "last_delivery_lag_ms": lag,
        }

    def _listen_forever(self) -> None:
        delay = 1.0
        while not self._stop.is_set():
            try:
                with psycopg.connect(database_url(), autocommit=True) as connection:
                    with connection.cursor() as cursor:
                        cursor.execute(f"LISTEN {CHANNEL}")
                    with self._lock:
                        self.listener_connected = True
                        self.listener_last_error = None
                    self._catch_up_all()
                    last_reconcile = time.monotonic()
                    while not self._stop.is_set():
                        notifications = list(connection.notifies(timeout=1, stop_after=100))
                        if notifications:
                            self.last_notification_at = datetime.now(UTC)
                            self._catch_up_all()
                            last_reconcile = time.monotonic()
                        elif time.monotonic() - last_reconcile >= 5:
                            self._catch_up_all()
                            last_reconcile = time.monotonic()
                delay = 1.0
            except psycopg.Error as error:
                with self._lock:
                    self.listener_connected = False
                    self.listener_last_error = type(error).__name__
                LOGGER.warning("event listener unavailable (%s)", type(error).__name__)
                self._stop.wait(delay)
                delay = min(delay * 2, 30.0)

    def _catch_up_all(self) -> None:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT m.id
                FROM matches m
                LEFT JOIN api_match_event_cursors c
                  ON c.world_id=m.world_id AND c.match_id=m.id
                WHERE m.world_id=%s
                  AND m.event_sequence > COALESCE(c.last_sequence,0)
                ORDER BY m.updated_at,m.id
                """,
                (WORLD_ID,),
            )
            match_ids = [str(row[0]) for row in cursor.fetchall()]
        for match_id in match_ids:
            if self._stop.is_set():
                return
            self._catch_up_match(match_id)

    def _catch_up_match(self, match_id: str) -> None:
        while not self._stop.is_set():
            with connect() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT COALESCE((
                        SELECT last_sequence FROM api_match_event_cursors
                        WHERE world_id=%s AND match_id=%s
                    ),0)
                    """,
                    (WORLD_ID, match_id),
                )
                cursor_row = cursor.fetchone()
                after = int(cursor_row[0]) if cursor_row else 0
                cursor.execute(
                    """
                    SELECT sequence,event_id,event_type,period,
                           game_clock_remaining_seconds,team_id,player_id,points,details,
                           committed_at
                    FROM match_events
                    WHERE world_id=%s AND match_id=%s AND sequence>%s
                    ORDER BY sequence LIMIT %s
                    """,
                    (WORLD_ID, match_id, after, MAX_EVENT_BATCH),
                )
                rows = cursor.fetchall()
                if not rows:
                    return
                cursor.execute(
                    """
                    SELECT m.status,m.home_points,m.away_points,m.period,m.event_sequence,
                           m.snapshot,m.started_at,m.finished_at,
                           f.home_team_id,f.away_team_id
                    FROM matches m
                    JOIN fixtures f ON f.id=m.fixture_id AND f.world_id=m.world_id
                    WHERE m.world_id=%s AND m.id=%s
                    """,
                    (WORLD_ID, match_id),
                )
                state_row = cursor.fetchone()
                if state_row is not None:
                    cursor.execute(
                        """
                        SELECT COALESCE(sum(points) FILTER (WHERE team_id=%s),0),
                               COALESCE(sum(points) FILTER (WHERE team_id=%s),0)
                        FROM match_events
                        WHERE world_id=%s AND match_id=%s AND sequence<=%s
                        """,
                        (state_row[8], state_row[9], WORLD_ID, match_id, after),
                    )
                    prior_score = cursor.fetchone()
                else:
                    prior_score = None
            if state_row is None:
                LOGGER.error("event rows reference missing match %s", match_id)
                return
            if prior_score is None:
                LOGGER.error("event score projection unavailable for match %s", match_id)
                return
            snapshot = state_row[5] if isinstance(state_row[5], dict) else {}
            projection: dict[str, object] = {
                "status": state_row[0],
                "home_points": state_row[1],
                "away_points": state_row[2],
                "period": state_row[3],
                "game_clock_remaining_seconds": snapshot.get("clock"),
                "event_sequence": state_row[4],
                "started_at": state_row[6].isoformat() if state_row[6] else None,
                "finished_at": state_row[7].isoformat() if state_row[7] else None,
            }
            public_events = [_public_event(row[:9]) for row in rows]
            activity_rows: list[dict[str, object]] = []
            home_score = int(prior_score[0])
            away_score = int(prior_score[1])
            with connect() as connection, connection.cursor() as cursor:
                for row in rows:
                    activity_type = ACTIVITY_TYPES.get(str(row[2]))
                    if activity_type is None:
                        if row[5] == state_row[8]:
                            home_score += int(row[7])
                        elif row[5] == state_row[9]:
                            away_score += int(row[7])
                        continue
                    if row[5] == state_row[8]:
                        home_score += int(row[7])
                    elif row[5] == state_row[9]:
                        away_score += int(row[7])
                    event_projection = {
                        "status": "finished" if row[2] == "GAME_FINAL" else "running",
                        "home_points": home_score,
                        "away_points": away_score,
                        "period": row[3],
                        "game_clock_remaining_seconds": row[4],
                        "event_sequence": row[0],
                        "started_at": state_row[6].isoformat() if state_row[6] else None,
                        "finished_at": row[9].isoformat()
                        if row[2] == "GAME_FINAL" and row[9]
                        else None,
                    }
                    payload = {
                        "schema_version": 1,
                        "type": activity_type,
                        "match_id": match_id,
                        "event": _public_event(row[:9]),
                        "match_state": event_projection,
                    }
                    cursor.execute(
                        """
                        INSERT INTO world_activity(
                            world_id,activity_type,match_id,match_event_id,
                            match_sequence,occurred_at,payload
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)
                        ON CONFLICT (world_id,match_event_id)
                            WHERE match_event_id IS NOT NULL DO NOTHING
                        RETURNING id,occurred_at,payload
                        """,
                        (
                            WORLD_ID,
                            activity_type,
                            match_id,
                            row[1],
                            row[0],
                            row[9],
                            json.dumps(payload),
                        ),
                    )
                    activity_row = cursor.fetchone()
                    if activity_row is not None:
                        activity_rows.append(_world_activity_message(
                            activity_row[0],
                            activity_type,
                            match_id,
                            row[1],
                            row[0],
                            activity_row[1],
                            activity_row[2],
                        ))
                cursor.execute(
                    """
                    INSERT INTO api_match_event_cursors(
                        world_id,match_id,last_sequence,updated_at
                    ) VALUES (%s,%s,%s,now())
                    ON CONFLICT (world_id,match_id) DO UPDATE SET
                        last_sequence=GREATEST(
                            api_match_event_cursors.last_sequence,
                            EXCLUDED.last_sequence
                        ),
                        updated_at=now()
                    """,
                    (WORLD_ID, match_id, rows[-1][0]),
                )
            self.publish_match(match_id, public_events, projection)
            for activity in activity_rows:
                self.publish_world(activity)
            committed_at = rows[-1][9]
            if committed_at is not None:
                self.last_event_at = committed_at
                self.last_delivery_lag_ms = max(
                    0,
                    int((datetime.now(UTC) - committed_at).total_seconds() * 1000),
                )


class ConnectionLimitError(Exception):
    """Raised when the process-level SSE connection budget is exhausted."""


EVENT_HUB = EventHub()
