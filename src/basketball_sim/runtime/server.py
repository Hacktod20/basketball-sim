"""Read-only observation API for committed simulation state."""

from __future__ import annotations

import ipaddress
import json
import logging
import mimetypes
import os
import queue
import signal
import threading
import time
from collections import deque
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import psycopg

from basketball_sim.runtime.api_v1 import handle_v1
from basketball_sim.runtime.database import connect
from basketball_sim.runtime.event_stream import (
    EVENT_HUB,
    WORLD_ID,
    ConnectionLimitError,
    _public_event,
)

LOGGER = logging.getLogger(__name__)


def _parse_allowed_origins(value: str) -> frozenset[str]:
    return frozenset(origin.strip() for origin in value.split(",") if origin.strip())


ALLOWED_ORIGINS = _parse_allowed_origins(
    os.environ.get(
        "BASKETBALL_SIM_ALLOWED_ORIGINS",
        os.environ.get(
            "BASKETBALL_SIM_ALLOWED_ORIGIN", "https://basketball.muizdev.xyz"
        ),
    )
)


class RateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: dict[str, deque[float]] = {}
        self.limit = int(os.environ.get("BASKETBALL_SIM_API_RATE_LIMIT", "120"))
        self.window_seconds = 60.0
        if not 1 <= self.limit <= 10_000:
            raise ValueError("BASKETBALL_SIM_API_RATE_LIMIT must be between 1 and 10000")

    def allow(self, client_ip: str) -> bool:
        now = time.monotonic()
        oldest = now - self.window_seconds
        with self._lock:
            if len(self._requests) > 10_000:
                self._requests = {
                    key: requests
                    for key, requests in self._requests.items()
                    if requests and requests[-1] > oldest
                }
            requests = self._requests.setdefault(client_ip, deque())
            while requests and requests[0] <= oldest:
                requests.popleft()
            if len(requests) >= self.limit:
                return False
            requests.append(now)
            return True


API_RATE_LIMITER = RateLimiter()


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: object) -> None:
    if isinstance(handler, Handler):
        handler.send_json(status, payload)
        return
    body = json.dumps(payload, sort_keys=True, default=_json_default).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _json_default(value: object) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def rows_as_dicts(
    rows: list[tuple[Any, ...]],
    names: tuple[str, ...],
) -> list[dict[str, object]]:
    return [dict(zip(names, row, strict=True)) for row in rows]


class Handler(BaseHTTPRequestHandler):
    server_version = "BasketballSim"
    sys_version = ""

    def send_json(
        self,
        status: int,
        payload: object,
        headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, sort_keys=True, default=_json_default).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Vary", "Origin")
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self._response_started = True
        self.wfile.write(body)

    def do_GET(self) -> None:
        if len(self.path) > 4096:
            self.send_json(414, {"error": {"code": "uri_too_long", "message": "URI too long"}})
            return
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        if path.startswith("/api/v1/"):
            client_ip = self._client_ip()
            if not API_RATE_LIMITER.allow(client_ip):
                self.send_json(
                    429,
                    {"error": {"code": "rate_limited", "message": "Too many requests"}},
                    {"Retry-After": "60"},
                )
                return
            try:
                handle_v1(self, path, query)
            except psycopg.Error as error:
                LOGGER.error("API database request failed (%s)", type(error).__name__)
                if not getattr(self, "_response_started", False):
                    self.send_json(
                        503,
                        {"error": {
                            "code": "service_unavailable",
                            "message": "The requested data is temporarily unavailable",
                        }},
                    )
            return

        if path == "/":
            self.send_json(200, {
                "service": "Basketball Sim API",
                "versioned_api": "/api/v1",
            })
            return
        if path == "/health":
            self.send_json(200, {"status": "alive"})
            return
        if path.startswith("/api/"):
            self.send_json(410, {
                "error": {
                    "code": "api_version_required",
                    "message": "Use the versioned API under /api/v1",
                }
            })
            return
        if path.startswith("/assets/nba/"):
            self._asset(path)
            return
        if path.startswith("/assets/"):
            self._asset(path)
            return
        if path == "/ready":
            try:
                with connect() as connection, connection.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT w.status,w.world_time,
                               max(h.updated_at) FILTER (WHERE h.role='coordinator'),
                               count(h.process_id) FILTER (
                                   WHERE h.role='match-worker'
                                     AND h.updated_at > now()-interval '10 seconds'
                               )
                        FROM worlds w
                        LEFT JOIN runtime_heartbeat h ON h.world_id=w.id
                        WHERE w.id=%s
                        GROUP BY w.id,w.status,w.world_time
                        """,
                        (WORLD_ID,),
                    )
                    row = cursor.fetchone()
            except psycopg.Error as error:
                LOGGER.error("Readiness database check failed (%s)", type(error).__name__)
                json_response(self, 503, {
                    "status": "degraded", "error": "database_unavailable"
                })
                return
            if row is None:
                json_response(self, 503, {"status": "not_initialized"})
                return
            heartbeat_at = row[2]
            fresh = (
                heartbeat_at is not None
                and (datetime.now(heartbeat_at.tzinfo) - heartbeat_at).total_seconds() < 10
            )
            stream_stats = EVENT_HUB.stats()
            status = (
                "ready"
                if row[0] == "running" and fresh and row[3] > 0
                and stream_stats["listener_connected"]
                else "degraded"
            )
            json_response(self, 200 if status == "ready" else 503, {
                "status": status,
                "world_time": row[1].isoformat(),
                "last_runtime_heartbeat": heartbeat_at.isoformat() if heartbeat_at else None,
                "match_workers": row[3],
                "event_stream": stream_stats,
            })
            return

        if path == "/api/world":
            with connect() as connection, connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT w.id,w.status,w.world_time,w.updated_at,
                           count(*) FILTER (WHERE f.status='running'),
                           count(*) FILTER (WHERE f.status='scheduled'),
                           count(*) FILTER (WHERE f.status='finished')
                    FROM worlds w
                    LEFT JOIN fixtures f ON f.world_id=w.id
                    WHERE w.id=%s
                    GROUP BY w.id,w.status,w.world_time,w.updated_at
                    """,
                    (WORLD_ID,),
                )
                row = cursor.fetchone()
            if row is None:
                json_response(self, 404, {"error": "world not initialized"})
                return
            json_response(self, 200, {
                "id": row[0],
                "status": row[1],
                "world_time": row[2].isoformat(),
                "updated_at": row[3].isoformat(),
                "active_matches": row[4],
                "scheduled_fixtures": row[5],
                "finished_matches": row[6],
            })
            return

        if path == "/api/fixtures":
            self._fixtures(query)
            return
        if path == "/api/matches":
            self._matches(query)
            return
        if path == "/api/standings":
            self._standings()
            return
        if path == "/api/teams":
            self._teams()
            return
        if path == "/api/players":
            self._players(query)
            return
        if path.startswith("/api/teams/"):
            self._team(path.removeprefix("/api/teams/"))
            return
        if path.startswith("/api/players/"):
            self._player(path.removeprefix("/api/players/"))
            return
        if path == "/api/events":
            self._events(query)
            return
        if path.startswith("/api/matches/"):
            suffix = path.removeprefix("/api/matches/").split("/")
            match_id = suffix[0]
            if len(suffix) == 2 and suffix[1] == "events":
                if query.get("stream") == ["1"]:
                    self._event_stream(match_id, query)
                else:
                    self._match_events(match_id, query)
                return
            if len(suffix) == 2 and suffix[1] == "players":
                self._match_players(match_id)
                return
            if len(suffix) == 1:
                self._match(match_id)
                return

        json_response(self, 404, {"error": "not found"})

    def do_OPTIONS(self) -> None:
        origin = self.headers.get("Origin")
        if origin not in ALLOWED_ORIGINS or not self.path.startswith("/api/v1/"):
            self.send_json(403, {
                "error": {"code": "origin_not_allowed", "message": "Origin not allowed"}
            })
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header(
            "Access-Control-Allow-Headers", "Accept, Content-Type, Last-Event-ID"
        )
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Vary", "Origin")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self) -> None:
        self._method_not_allowed()

    def do_HEAD(self) -> None:
        self._method_not_allowed()

    def do_PUT(self) -> None:
        self._method_not_allowed()

    def do_PATCH(self) -> None:
        self._method_not_allowed()

    def do_DELETE(self) -> None:
        self._method_not_allowed()

    def _method_not_allowed(self) -> None:
        self.send_json(
            405,
            {"error": {"code": "method_not_allowed", "message": "Method not allowed"}},
            {"Allow": "GET, OPTIONS"},
        )

    def _client_ip(self) -> str:
        remote = self.client_address[0]
        if remote in {"127.0.0.1", "::1"}:
            forwarded = self.headers.get("X-Real-IP", "")
            try:
                return str(ipaddress.ip_address(forwarded))
            except ValueError:
                pass
        return remote

    def _stream_cursor(self, query: dict[str, list[str]]) -> int:
        header_cursor = self.headers.get("Last-Event-ID")
        values = query.get("after")
        if header_cursor is not None:
            raw = header_cursor.strip()
        elif values is None:
            raw = "0"
        elif len(values) == 1:
            raw = values[0]
        else:
            raise ValueError("after must be provided once")
        try:
            cursor = int(raw)
        except ValueError as error:
            raise ValueError("event cursor must be an integer") from error
        if not 0 <= cursor <= 2**63 - 1:
            raise ValueError("event cursor is out of range")
        return cursor

    def _send_sse_headers(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Vary", "Origin")
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
        self.end_headers()
        self._response_started = True
        self.connection.settimeout(30)

    def _write_sse(self, event_type: str, payload: dict[str, object], event_id: int | None) -> None:
        if event_id is not None:
            self.wfile.write(f"id: {event_id}\n".encode())
        self.wfile.write(f"event: {event_type}\n".encode())
        data = json.dumps(payload, separators=(",", ":"), default=_json_default)
        self.wfile.write(
            f"data: {data}\n\n".encode()
        )
        self.wfile.flush()

    def _match_projection(self, match_id: str) -> dict[str, object] | None:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT COALESCE(m.status,f.status),
                       COALESCE(m.home_points,0),COALESCE(m.away_points,0),
                       COALESCE(m.period,0),COALESCE(m.event_sequence,0),
                       m.snapshot,m.started_at,m.finished_at
                FROM fixtures f
                LEFT JOIN matches m ON m.fixture_id=f.id AND m.world_id=f.world_id
                WHERE f.world_id=%s AND (m.id=%s OR f.id=%s)
                """,
                (WORLD_ID, match_id, match_id),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        snapshot = row[5] if isinstance(row[5], dict) else {}
        return {
            "status": row[0],
            "home_points": row[1],
            "away_points": row[2],
            "period": row[3],
            "game_clock_remaining_seconds": snapshot.get("clock"),
            "event_sequence": row[4],
            "started_at": row[6],
            "finished_at": row[7],
        }

    def _match_event_page(
        self, match_id: str, after: int, limit: int = 50
    ) -> list[tuple[Any, ...]]:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT sequence,event_id,event_type,period,
                       game_clock_remaining_seconds,team_id,player_id,points,
                       details,committed_at
                FROM match_events
                WHERE world_id=%s AND match_id=%s AND sequence>%s
                ORDER BY sequence LIMIT %s
                """,
                (WORLD_ID, match_id, after, limit),
            )
            return cursor.fetchall()

    def _send_match_batch(
        self,
        match_id: str,
        rows: list[tuple[Any, ...]],
        projection: dict[str, object],
    ) -> int:
        events = [_public_event(row[:9]) for row in rows]
        last_sequence = int(rows[-1][0])
        self._write_sse(
            "match_update",
            {
                "schema_version": 1,
                "match_id": match_id,
                "events": events,
                "match_state": projection,
                "box_score_version": projection["event_sequence"],
            },
            last_sequence,
        )
        return last_sequence

    def _send_match_reset(self, match_id: str, current_sequence: int) -> None:
        self._write_sse(
            "reset",
            {
                "schema_version": 1,
                "match_id": match_id,
                "reason": "sequence_gap",
                "required_snapshot_sequence": current_sequence,
            },
            None,
        )

    def stream_match(self, match_id: str, query: dict[str, list[str]]) -> None:
        try:
            after = self._stream_cursor(query)
        except ValueError as error:
            self.send_json(
                400,
                {"error": {"code": "invalid_cursor", "message": str(error)}},
            )
            return
        projection = self._match_projection(match_id)
        if projection is None:
            self.send_json(
                404,
                {"error": {"code": "match_not_found", "message": "Match not found"}},
            )
            return
        sequence_value = projection.get("event_sequence")
        if not isinstance(sequence_value, int):
            self.send_json(
                500,
                {"error": {
                    "code": "invalid_match_state",
                    "message": "Match event sequence is unavailable",
                }},
            )
            return
        current_sequence = sequence_value
        if self.headers.get("Last-Event-ID") is None and "after" not in query:
            after = current_sequence
        if after > current_sequence:
            self.send_json(
                409,
                {
                    "error": {
                        "code": "cursor_ahead",
                        "message": "Event cursor is ahead of the match",
                    }
                },
            )
            return
        try:
            subscriber = EVENT_HUB.subscribe(
                "match", match_id, self._client_ip(), after
            )
        except ConnectionLimitError:
            self.send_json(
                429,
                {"error": {
                    "code": "sse_connection_limit",
                    "message": "Live connection limit reached",
                }},
                {"Retry-After": "10"},
            )
            return
        try:
            self._send_sse_headers()
            last_sent = after
            while True:
                rows = self._match_event_page(match_id, last_sent)
                if rows:
                    if int(rows[0][0]) != last_sent + 1:
                        self._send_match_reset(match_id, current_sequence)
                        return
                    for previous, current in zip(rows, rows[1:], strict=False):
                        if int(current[0]) != int(previous[0]) + 1:
                            self._send_match_reset(match_id, current_sequence)
                            return
                    projection = self._match_projection(match_id)
                    if projection is None:
                        return
                    last_sent = self._send_match_batch(match_id, rows, projection)
                    continue
                if last_sent < current_sequence:
                    self._send_match_reset(match_id, current_sequence)
                    return
                break

            while not subscriber.closed.is_set():
                try:
                    message = subscriber.queue.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                raw_events = message.get("events")
                raw_projection = message.get("match_state")
                if not isinstance(raw_events, list) or not isinstance(raw_projection, dict):
                    continue
                events = [
                    event for event in raw_events
                    if isinstance(event, dict)
                    and isinstance(event.get("sequence"), int)
                    and int(event["sequence"]) > last_sent
                ]
                if not events:
                    continue
                if int(events[0]["sequence"]) != last_sent + 1:
                    self._send_match_reset(
                        match_id, int(raw_projection["event_sequence"])
                    )
                    return
                if any(
                    int(current["sequence"]) != int(previous["sequence"]) + 1
                    for previous, current in zip(events, events[1:], strict=False)
                ):
                    self._send_match_reset(
                        match_id, int(raw_projection["event_sequence"])
                    )
                    return
                last_sent = int(events[-1]["sequence"])
                self._write_sse(
                    "match_update",
                    {
                        "schema_version": 1,
                        "match_id": match_id,
                        "events": events,
                        "match_state": raw_projection,
                        "box_score_version": raw_projection.get("event_sequence"),
                    },
                    last_sent,
                )
        except psycopg.Error as error:
            LOGGER.warning("match stream replay failed (%s)", type(error).__name__)
            if getattr(self, "_response_started", False):
                try:
                    self._write_sse(
                        "stream_error",
                        {"code": "temporarily_unavailable", "recoverable": True},
                        None,
                    )
                except OSError:
                    return
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            return
        finally:
            EVENT_HUB.unsubscribe(subscriber)

    def _world_activity_page(self, after: int, limit: int = 50) -> list[tuple[Any, ...]]:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id,activity_type,match_id,match_event_id,match_sequence,
                       occurred_at,payload
                FROM world_activity
                WHERE world_id=%s AND id>%s
                ORDER BY id LIMIT %s
                """,
                (WORLD_ID, after, limit),
            )
            return cursor.fetchall()

    def _send_world_activity(self, row: tuple[Any, ...]) -> int:
        self._write_sse(
            "world_activity",
            {
                "schema_version": 1,
                "id": row[0],
                "type": row[1],
                "match_id": row[2],
                "event_id": row[3],
                "match_sequence": row[4],
                "occurred_at": row[5],
                "payload": row[6],
            },
            int(row[0]),
        )
        return int(row[0])

    def stream_world(self, query: dict[str, list[str]]) -> None:
        try:
            after = self._stream_cursor(query)
        except ValueError as error:
            self.send_json(
                400,
                {"error": {"code": "invalid_cursor", "message": str(error)}},
            )
            return
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT COALESCE(max(id),0) FROM world_activity WHERE world_id=%s",
                (WORLD_ID,),
            )
            cursor_row = cursor.fetchone()
            current_cursor = int(cursor_row[0]) if cursor_row else 0
        if self.headers.get("Last-Event-ID") is None and "after" not in query:
            after = current_cursor
        if after > current_cursor:
            self.send_json(
                409,
                {"error": {"code": "cursor_ahead", "message": "Activity cursor is ahead"}},
            )
            return
        try:
            subscriber = EVENT_HUB.subscribe(
                "world", WORLD_ID, self._client_ip(), after
            )
        except ConnectionLimitError:
            self.send_json(
                429,
                {"error": {
                    "code": "sse_connection_limit",
                    "message": "Live connection limit reached",
                }},
                {"Retry-After": "10"},
            )
            return
        try:
            self._send_sse_headers()
            last_sent = after
            while True:
                rows = self._world_activity_page(last_sent)
                for row in rows:
                    if int(row[0]) <= last_sent:
                        continue
                    last_sent = self._send_world_activity(row)
                if len(rows) < 50:
                    break
            while not subscriber.closed.is_set():
                try:
                    activity = subscriber.queue.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
                    continue
                activity_id = activity.get("id")
                if not isinstance(activity_id, int) or activity_id <= last_sent:
                    continue
                self._write_sse("world_activity", activity, activity_id)
                last_sent = activity_id
        except psycopg.Error as error:
            LOGGER.warning("world stream replay failed (%s)", type(error).__name__)
            if getattr(self, "_response_started", False):
                try:
                    self._write_sse(
                        "stream_error",
                        {"code": "temporarily_unavailable", "recoverable": True},
                        None,
                    )
                except OSError:
                    return
        except (BrokenPipeError, ConnectionResetError, TimeoutError, OSError):
            return
        finally:
            EVENT_HUB.unsubscribe(subscriber)

    def _fixtures(self, query: dict[str, list[str]]) -> None:
        status = query.get("status", [""])[0]
        limit = self._integer_query(query, "limit", 100, 1, 500)
        if limit is None:
            return
        with connect() as connection, connection.cursor() as cursor:
            if status:
                cursor.execute(
                    """
                    SELECT id,season_id,stage,home_team_id,away_team_id,status,tipoff_utc
                    FROM fixtures WHERE world_id=%s AND status=%s
                    ORDER BY tipoff_utc LIMIT %s
                    """,
                    (WORLD_ID, status, limit),
                )
            else:
                cursor.execute(
                    """
                    SELECT id,season_id,stage,home_team_id,away_team_id,status,tipoff_utc
                    FROM fixtures WHERE world_id=%s
                    ORDER BY tipoff_utc LIMIT %s
                    """,
                    (WORLD_ID, limit),
                )
            rows = cursor.fetchall()
        json_response(
            self,
            200,
            rows_as_dicts(
                rows,
                ("id", "season_id", "stage", "home_team_id", "away_team_id",
                 "status", "tipoff_utc"),
            ),
        )

    def _matches(self, query: dict[str, list[str]]) -> None:
        status = query.get("status", [""])[0]
        limit = self._integer_query(query, "limit", 100, 1, 500)
        if limit is None:
            return
        with connect() as connection, connection.cursor() as cursor:
            if status:
                cursor.execute(
                    """
                    SELECT id,fixture_id,status,event_sequence,period,
                           home_points,away_points,started_at,finished_at
                    FROM matches WHERE world_id=%s AND status=%s
                    ORDER BY updated_at DESC LIMIT %s
                    """,
                    (WORLD_ID, status, limit),
                )
            else:
                cursor.execute(
                    """
                    SELECT id,fixture_id,status,event_sequence,period,
                           home_points,away_points,started_at,finished_at
                    FROM matches WHERE world_id=%s
                    ORDER BY updated_at DESC LIMIT %s
                    """,
                    (WORLD_ID, limit),
                )
            rows = cursor.fetchall()
        json_response(
            self,
            200,
            rows_as_dicts(
                rows,
                ("id", "fixture_id", "status", "event_sequence", "period",
                 "home_points", "away_points", "started_at", "finished_at"),
            ),
        )

    def _standings(self) -> None:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT s.team_id,t.display_name,s.wins,s.losses,
                       s.points_for,s.points_against
                FROM standings s
                JOIN teams t ON t.id=s.team_id
                WHERE s.world_id=%s
                ORDER BY s.wins DESC,
                         (s.points_for-s.points_against) DESC,
                         s.team_id
                """,
                (WORLD_ID,),
            )
            rows = cursor.fetchall()
        json_response(
            self,
            200,
            rows_as_dicts(
                rows,
                ("team_id", "display_name", "wins", "losses",
                 "points_for", "points_against"),
            ),
        )

    def _teams(self) -> None:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id,nba_team_id,abbreviation,display_name,conference,
                       division,venue_timezone,logo_path
                FROM teams WHERE world_id=%s ORDER BY id
                """,
                (WORLD_ID,),
            )
            rows = cursor.fetchall()
        json_response(
            self,
            200,
            rows_as_dicts(rows, (
                "id", "nba_team_id", "abbreviation", "display_name",
                "conference", "division", "venue_timezone", "logo_path",
            )),
        )

    def _team(self, team_id: str) -> None:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id,nba_team_id,abbreviation,display_name,conference,
                       division,venue_timezone,logo_path
                FROM teams WHERE id=%s AND world_id=%s
                """,
                (team_id, WORLD_ID),
            )
            team = cursor.fetchone()
            if team is None:
                json_response(self, 404, {"error": "team not found"})
                return
            cursor.execute(
                """
                SELECT p.id,p.display_name,p.profile,r.starter,r.roster_order
                FROM rosters r JOIN players p ON p.id=r.player_id
                WHERE r.world_id=%s AND r.team_id=%s
                ORDER BY r.roster_order
                """,
                (WORLD_ID, team_id),
            )
            players = cursor.fetchall()
        json_response(self, 200, {
            "team": dict(zip(
                ("id", "nba_team_id", "abbreviation", "display_name",
                 "conference", "division", "venue_timezone", "logo_path"),
                team,
                strict=True,
            )),
            "players": rows_as_dicts(
                players,
                ("id", "display_name", "attributes", "starter", "roster_order"),
            ),
        })

    def _players(self, query: dict[str, list[str]]) -> None:
        limit = self._integer_query(query, "limit", 500, 1, 2000)
        if limit is None:
            return
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT p.player_id,p.display_name,p.first_season,p.last_season,
                       p.position,p.height_inches,p.weight_pounds,
                       r.profile,r.confidence,r.sample_size
                FROM nba_players p
                LEFT JOIN nba_player_profiles r ON r.player_id=p.player_id
                ORDER BY p.display_name LIMIT %s
                """,
                (limit,),
            )
            rows = cursor.fetchall()
        json_response(
            self,
            200,
            rows_as_dicts(rows, (
                "id", "display_name", "first_season", "last_season",
                "position", "height_inches", "weight_pounds",
                "derived_profile", "confidence", "sample_size",
            )),
        )

    def _asset(self, path: str) -> None:
        public_root = (Path(__file__).resolve().parents[3] / "frontend" / "public").resolve()
        if path.startswith("/assets/nba/"):
            root = (public_root / "nba").resolve()
            relative = path.removeprefix("/assets/nba/")
        else:
            root = public_root.resolve()
            relative = path.removeprefix("/assets/")
        file_path = (root / relative).resolve()
        if root not in file_path.parents:
            json_response(self, 404, {"error": "asset not found"})
            return
        if not file_path.is_file():
            json_response(self, 404, {"error": "asset not found"})
            return
        content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "public, max-age=86400")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _player(self, player_id: str) -> None:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT p.player_id,p.display_name,p.position,
                       p.height_inches,p.weight_pounds,r.profile,
                       r.confidence,r.sample_size,
                       membership.team_id,membership.two_way
                FROM nba_players p
                LEFT JOIN nba_player_profiles r ON r.player_id=p.player_id
                LEFT JOIN LATERAL (
                    SELECT rd.team_id,rd.two_way
                    FROM nba_rosters_daily rd
                    WHERE rd.player_id=p.player_id AND rd.season=2027
                    ORDER BY rd.as_of_date DESC LIMIT 1
                ) membership ON TRUE
                WHERE p.player_id=%s
                """,
                (player_id,),
            )
            row = cursor.fetchone()
            if row is None:
                json_response(self, 404, {"error": "player not found"})
                return
            cursor.execute(
                """
                SELECT season,season_type,team_id,age,gp,min,stats,source
                FROM nba_player_seasons
                WHERE player_id=%s
                ORDER BY season DESC,season_type
                LIMIT 30
                """,
                (player_id,),
            )
            history = cursor.fetchall()
            cursor.execute(
                """
                SELECT match_id,points,field_goals_made,field_goals_attempted,
                       three_pointers_made,three_pointers_attempted,
                       free_throws_made,free_throws_attempted,rebounds,assists,turnovers,
                       minutes_seconds,personal_fouls
                FROM player_box_scores WHERE player_id=%s AND world_id=%s
                ORDER BY match_id DESC LIMIT 50
                """,
                (player_id, WORLD_ID),
            )
            stats = cursor.fetchall()
        json_response(self, 200, {
            "id": row[0],
            "display_name": row[1],
            "position": row[2],
            "height_inches": row[3],
            "weight_pounds": row[4],
            "attributes": row[5],
            "profile_confidence": row[6],
            "profile_sample_size": row[7],
            "team_id": row[8],
            "two_way": row[9],
            "season_history": rows_as_dicts(
                history,
                ("season", "season_type", "team_id", "age", "games_played",
                 "minutes", "statistics", "source"),
            ),
            "recent_games": rows_as_dicts(
                stats,
                ("match_id", "points", "field_goals_made", "field_goals_attempted",
                 "three_pointers_made", "three_pointers_attempted",
                 "free_throws_made", "free_throws_attempted", "rebounds",
                 "assists", "turnovers", "minutes_seconds", "personal_fouls"),
            ),
        })

    def _match(self, match_id: str) -> None:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id,fixture_id,status,event_sequence,home_points,away_points,
                       period,snapshot,result,started_at,finished_at
                FROM matches WHERE id=%s AND world_id=%s
                """,
                (match_id, WORLD_ID),
            )
            row = cursor.fetchone()
        if row is None:
            json_response(self, 404, {"error": "match not found"})
            return
        snapshot = row[7] or {}
        json_response(self, 200, {
            "id": row[0],
            "fixture_id": row[1],
            "status": row[2],
            "event_sequence": row[3],
            "home_points": row[4],
            "away_points": row[5],
            "period": row[6],
            "game_clock_remaining_seconds": snapshot.get("clock"),
            "active_lineups": snapshot.get("active_lineups", {}),
            "player_fatigue": snapshot.get("player_fatigue", {}),
            "result": row[8],
            "started_at": row[9].isoformat() if row[9] else None,
            "finished_at": row[10].isoformat() if row[10] else None,
        })

    def _match_players(self, match_id: str) -> None:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT player_id,team_id,points,field_goals_made,field_goals_attempted,
                       three_pointers_made,three_pointers_attempted,
                       free_throws_made,free_throws_attempted,rebounds,assists,turnovers,
                       minutes_seconds,personal_fouls
                FROM player_box_scores
                WHERE world_id=%s AND match_id=%s ORDER BY team_id,player_id
                """,
                (WORLD_ID, match_id),
            )
            rows = cursor.fetchall()
        json_response(
            self,
            200,
            rows_as_dicts(
                rows,
                ("player_id", "team_id", "points", "field_goals_made",
                 "field_goals_attempted", "three_pointers_made",
                 "three_pointers_attempted", "free_throws_made",
                 "free_throws_attempted", "rebounds", "assists", "turnovers",
                 "minutes_seconds", "personal_fouls"),
            ),
        )

    def _events(self, query: dict[str, list[str]]) -> None:
        match_id = query.get("match_id", [""])[0]
        after = self._integer_query(query, "after", 0, 0, 2**63 - 1)
        limit = self._integer_query(query, "limit", 200, 1, 1000)
        if after is None or limit is None:
            return
        if not match_id:
            json_response(self, 400, {"error": "match_id is required"})
            return
        self._query_events(match_id, after, limit)

    def _match_events(self, match_id: str, query: dict[str, list[str]]) -> None:
        after = self._integer_query(query, "after", 0, 0, 2**63 - 1)
        limit = self._integer_query(query, "limit", 200, 1, 1000)
        if after is not None and limit is not None:
            self._query_events(match_id, after, limit)

    def _query_events(self, match_id: str, after: int, limit: int) -> None:
        with connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT sequence,event_id,event_type,period,
                       game_clock_remaining_seconds,team_id,player_id,points,details
                FROM match_events
                WHERE world_id=%s AND match_id=%s AND sequence>%s
                ORDER BY sequence LIMIT %s
                """,
                (WORLD_ID, match_id, after, limit),
            )
            rows = cursor.fetchall()
        json_response(
            self,
            200,
            rows_as_dicts(
                rows,
                ("sequence", "event_id", "event_type", "period",
                 "game_clock_remaining_seconds", "team_id", "player_id",
                 "points", "details"),
            ),
        )

    def _event_stream(self, match_id: str, query: dict[str, list[str]]) -> None:
        after = self._integer_query(query, "after", 0, 0, 2**63 - 1)
        if after is None:
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        try:
            while True:
                with connect() as connection, connection.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT sequence,event_id,event_type,period,
                               game_clock_remaining_seconds,team_id,player_id,points,details
                        FROM match_events
                        WHERE world_id=%s AND match_id=%s AND sequence>%s
                        ORDER BY sequence LIMIT 200
                        """,
                        (WORLD_ID, match_id, after),
                    )
                    rows = cursor.fetchall()
                for row in rows:
                    payload = {
                        "sequence": row[0],
                        "event_id": row[1],
                        "event_type": row[2],
                        "period": row[3],
                        "game_clock_remaining_seconds": row[4],
                        "team_id": row[5],
                        "player_id": row[6],
                        "points": row[7],
                        "details": row[8],
                    }
                    self.wfile.write(
                        f"id: {row[0]}\ndata: {json.dumps(payload)}\n\n".encode()
                    )
                    after = row[0]
                if not rows:
                    self.wfile.write(b": keepalive\n\n")
                self.wfile.flush()
                time.sleep(1)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _integer_query(
        self,
        query: dict[str, list[str]],
        key: str,
        default: int,
        minimum: int,
        maximum: int,
    ) -> int | None:
        try:
            value = int(query.get(key, [str(default)])[0])
        except ValueError:
            json_response(self, 400, {"error": f"{key} must be an integer"})
            return None
        if not minimum <= value <= maximum:
            json_response(self, 400, {"error": f"{key} must be between {minimum} and {maximum}"})
            return None
        return value

class ObserverHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    request_queue_size = 64


def main() -> None:
    host = os.environ.get("BASKETBALL_SIM_API_HOST", "127.0.0.1")
    port = int(os.environ.get("BASKETBALL_SIM_API_PORT", "8080"))
    server = ObserverHTTPServer((host, port), Handler)
    EVENT_HUB.start()

    def request_shutdown(_signum: int, _frame: Any) -> None:
        threading.Thread(target=server.shutdown, name="api-shutdown", daemon=True).start()

    previous_sigterm = signal.signal(signal.SIGTERM, request_shutdown)
    previous_sigint = signal.signal(signal.SIGINT, request_shutdown)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        EVENT_HUB.stop()
        server.server_close()
        signal.signal(signal.SIGTERM, previous_sigterm)
        signal.signal(signal.SIGINT, previous_sigint)
