"""Versioned, public DTOs for the read-only basketball world API."""

from __future__ import annotations

import base64
import json
import math
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from basketball_sim.runtime.database import connect
from basketball_sim.runtime.event_stream import WORLD_ID


class RequestHandler(Protocol):
    headers: Any

    def send_json(
        self, status: int, payload: object, headers: dict[str, str] | None = None
    ) -> None: ...

    def stream_match(self, match_id: str, query: dict[str, list[str]]) -> None: ...

    def stream_world(self, query: dict[str, list[str]]) -> None: ...


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def handle_v1(
    handler: RequestHandler,
    path: str,
    query: dict[str, list[str]],
) -> bool:
    if not path.startswith("/api/v1/"):
        return False
    try:
        _dispatch(handler, path.removeprefix("/api/v1"), query)
    except ApiError as error:
        handler.send_json(error.status, {
            "error": {"code": error.code, "message": error.message}
        })
    return True


def _dispatch(
    handler: RequestHandler,
    path: str,
    query: dict[str, list[str]],
) -> None:
    if path == "/health":
        handler.send_json(200, {"status": "ok", "api_version": "v1"})
    elif path == "/world":
        _world(handler)
    elif path == "/world/activity":
        _world_activity(handler, query)
    elif path == "/world/stream":
        handler.stream_world(query)
    elif path == "/competitions":
        _competitions(handler)
    elif path == "/seasons":
        _seasons(handler, query)
    elif path == "/fixtures":
        _fixtures(handler, query)
    elif path == "/matches":
        _matches(handler, query)
    elif path == "/standings":
        _standings(handler, query)
    elif path == "/teams":
        _teams(handler, query)
    elif path == "/players":
        _players(handler, query)
    elif path.startswith("/matches/"):
        parts = path.removeprefix("/matches/").split("/")
        if not parts[0]:
            raise ApiError(404, "not_found", "Resource not found")
        if len(parts) == 1:
            _match(handler, parts[0])
        elif len(parts) == 2 and parts[1] == "events":
            _match_events(handler, parts[0], query)
        elif len(parts) == 2 and parts[1] == "box-score":
            _box_score(handler, parts[0])
        elif len(parts) == 2 and parts[1] == "stream":
            handler.stream_match(parts[0], query)
        else:
            raise ApiError(404, "not_found", "Resource not found")
    elif path.startswith("/teams/"):
        team_id = path.removeprefix("/teams/")
        if not team_id or "/" in team_id:
            raise ApiError(404, "not_found", "Resource not found")
        _team(handler, team_id, query)
    elif path.startswith("/players/"):
        parts = path.removeprefix("/players/").split("/")
        if not parts[0]:
            raise ApiError(404, "not_found", "Resource not found")
        if len(parts) == 1:
            _player(handler, parts[0], query)
        elif len(parts) == 2 and parts[1] == "games":
            _player_games(handler, parts[0], query)
        elif len(parts) == 2 and parts[1] == "history":
            _player_history(handler, parts[0], query)
        else:
            raise ApiError(404, "not_found", "Resource not found")
    else:
        raise ApiError(404, "not_found", "Resource not found")


def _one(query: dict[str, list[str]], key: str, default: str = "") -> str:
    values = query.get(key)
    if values is None:
        return default
    if len(values) != 1:
        raise ApiError(400, "invalid_parameter", f"{key} must be provided once")
    return values[0]


def _integer(
    query: dict[str, list[str]],
    key: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    raw = _one(query, key, str(default))
    try:
        value = int(raw)
    except ValueError as error:
        raise ApiError(400, "invalid_parameter", f"{key} must be an integer") from error
    if not minimum <= value <= maximum:
        raise ApiError(
            400, "invalid_parameter", f"{key} must be between {minimum} and {maximum}"
        )
    return value


def _date(query: dict[str, list[str]], key: str) -> date | None:
    raw = _one(query, key)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError as error:
        raise ApiError(400, "invalid_parameter", f"{key} must use YYYY-MM-DD") from error


def _cursor(query: dict[str, list[str]]) -> tuple[str, str] | None:
    token = _one(query, "cursor")
    if not token:
        return None
    try:
        padded = token + "=" * (-len(token) % 4)
        value = json.loads(base64.urlsafe_b64decode(padded.encode()).decode())
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ApiError(400, "invalid_cursor", "cursor is invalid") from error
    if (
        not isinstance(value, list)
        or len(value) != 2
        or not all(isinstance(item, str) for item in value)
    ):
        raise ApiError(400, "invalid_cursor", "cursor is invalid")
    return value[0], value[1]


def _encode_cursor(first: object, second: object) -> str:
    raw = json.dumps([str(first), str(second)], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _current_season(cursor: Any) -> str | None:
    cursor.execute(
        """
        SELECT season_id
        FROM fixtures
        WHERE world_id=%s
        GROUP BY season_id
        ORDER BY max(tipoff_utc) DESC, season_id
        LIMIT 1
        """,
        (WORLD_ID,),
    )
    row = cursor.fetchone()
    return str(row[0]) if row else None


def _world(handler: RequestHandler) -> None:
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT w.id,w.status,w.world_time,w.updated_at,
                   count(f.id) FILTER (WHERE f.status IN ('claimed','running')),
                   count(f.id) FILTER (WHERE f.status IN ('scheduled','claimed')),
                   count(f.id) FILTER (WHERE f.status='finished'),
                   count(f.id) FILTER (WHERE f.status='cancelled')
            FROM worlds w
            LEFT JOIN fixtures f ON f.world_id=w.id
            WHERE w.id=%s
            GROUP BY w.id,w.status,w.world_time,w.updated_at
            """,
            (WORLD_ID,),
        )
        row = cursor.fetchone()
        season_id = _current_season(cursor)
        if season_id is None:
            round_row = None
            round_summary = None
        else:
            cursor.execute(
                """
                SELECT round_number,status,activated_at,completed_at,break_ends_at
                FROM competition_rounds
                WHERE world_id=%s AND season_id=%s
                  AND status IN ('active','intermission')
                ORDER BY round_number DESC
                LIMIT 1
                """,
                (WORLD_ID, season_id),
            )
            round_row = cursor.fetchone()
            cursor.execute(
                """
                SELECT count(*),
                       max(round_number) FILTER (
                           WHERE status IN ('completed','intermission')
                       )
                FROM competition_rounds
                WHERE world_id=%s AND season_id=%s
                """,
                (WORLD_ID, season_id),
            )
            round_summary = cursor.fetchone()
    if row is None:
        raise ApiError(404, "world_not_found", "World is not initialized")
    current_round = None
    if round_row is not None:
        current_round = {
            "round_number": round_row[0],
            "status": round_row[1],
            "activated_at": round_row[2],
            "completed_at": round_row[3],
            "break_ends_at": round_row[4],
        }
    handler.send_json(200, {
        "id": row[0],
        "status": row[1],
        "simulation_time": row[2],
        "updated_at": row[3],
        "active_matches": row[4],
        "scheduled_fixtures": row[5],
        "completed_matches": row[6],
        "cancelled_fixtures": row[7],
        "current_season_id": season_id,
        "competition_id": WORLD_ID,
        "current_round": current_round,
        "round_count": round_summary[0] if round_summary else 0,
        "last_completed_round_number": (
            round_summary[1] if round_summary else None
        ),
        "api_version": "v1",
    })


def _competitions(handler: RequestHandler) -> None:
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT count(DISTINCT season_id),min(tipoff_utc),max(tipoff_utc)
            FROM fixtures WHERE world_id=%s
            """,
            (WORLD_ID,),
        )
        row = cursor.fetchone()
    if row is None:
        raise ApiError(503, "service_unavailable", "Competition data is unavailable")
    handler.send_json(200, {
        "data": [{
            "id": WORLD_ID,
            "name": "Basketball Sim World",
            "model": "world_scoped_seasons",
            "season_count": row[0],
            "first_scheduled_at": row[1],
            "last_scheduled_at": row[2],
        }]
    })


def _seasons(handler: RequestHandler, query: dict[str, list[str]]) -> None:
    competition_id = _one(query, "competition_id", WORLD_ID)
    if competition_id != WORLD_ID:
        raise ApiError(404, "competition_not_found", "Competition not found")
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT f.season_id,min(f.tipoff_utc),max(f.tipoff_utc),
                   count(*) FILTER (WHERE f.status IN ('scheduled','claimed')),
                   count(*) FILTER (WHERE f.status='running'),
                   count(*) FILTER (WHERE f.status='finished'),
                   count(DISTINCT f.stage),
                   array_agg(DISTINCT f.stage ORDER BY f.stage)
            FROM fixtures f
            WHERE f.world_id=%s
            GROUP BY f.season_id
            ORDER BY max(f.tipoff_utc) DESC,f.season_id
            """,
            (WORLD_ID,),
        )
        rows = cursor.fetchall()
        current = _current_season(cursor)
    handler.send_json(200, {
        "data": [{
            "id": row[0],
            "competition_id": WORLD_ID,
            "is_current": row[0] == current,
            "scheduled_start": row[1],
            "scheduled_end": row[2],
            "scheduled_fixtures": row[3],
            "live_matches": row[4],
            "completed_matches": row[5],
            "stage_count": row[6],
            "stages": row[7],
        } for row in rows]
    })


def _fixture_filters(
    query: dict[str, list[str]], alias: str = "f"
) -> tuple[list[str], list[object]]:
    clauses = [f"{alias}.world_id=%s"]
    params: list[object] = [WORLD_ID]
    timezone_name = _one(query, "timezone", "UTC")
    try:
        timezone = ZoneInfo(timezone_name)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise ApiError(
            400,
            "invalid_parameter",
            "timezone must be a valid IANA timezone",
        ) from error
    season_id = _one(query, "season_id")
    if season_id:
        clauses.append(f"{alias}.season_id=%s")
        params.append(season_id)
    stage = _one(query, "stage")
    if stage:
        clauses.append(f"{alias}.stage=%s")
        params.append(stage)
    if _one(query, "round_number"):
        clauses.append(f"{alias}.round_number=%s")
        params.append(_integer(query, "round_number", 0, 1, 1000))
    team_id = _one(query, "team_id")
    if team_id:
        clauses.append(f"(%s IN ({alias}.home_team_id,{alias}.away_team_id))")
        params.append(team_id)
    status = _one(query, "status")
    if status:
        statuses = {
            "scheduled": ("scheduled", "claimed"),
            "live": ("running",),
            "finished": ("finished",),
            "cancelled": ("cancelled",),
        }
        selected = statuses.get(status)
        if selected is None:
            raise ApiError(
                400, "invalid_parameter",
                "status must be scheduled, live, finished, or cancelled",
            )
        clauses.append(f"{alias}.status = ANY(%s)")
        params.append(list(selected))
    selected_date = _date(query, "date")
    if selected_date is not None:
        start = datetime.combine(selected_date, time.min, tzinfo=timezone).astimezone(UTC)
        clauses.append(f"{alias}.tipoff_utc >= %s AND {alias}.tipoff_utc < %s")
        end = datetime.combine(
            selected_date + timedelta(days=1), time.min, tzinfo=timezone
        ).astimezone(UTC)
        params.extend((start, end))
    from_date = _date(query, "from")
    to_date = _date(query, "to")
    if from_date:
        clauses.append(f"{alias}.tipoff_utc >= %s")
        params.append(datetime.combine(from_date, time.min, tzinfo=timezone).astimezone(UTC))
    if to_date:
        clauses.append(f"{alias}.tipoff_utc < %s")
        params.append(
            datetime.combine(
                to_date + timedelta(days=1), time.min, tzinfo=timezone
            ).astimezone(UTC)
        )
    return clauses, params


FIXTURE_SELECT = """
SELECT f.id,f.season_id,f.stage,f.status,f.tipoff_utc,
       f.home_team_id,ht.display_name,ht.abbreviation,ht.logo_path,
       f.away_team_id,at.display_name,at.abbreviation,at.logo_path,
       m.id,m.status,m.home_points,m.away_points,m.period,m.event_sequence,
       m.snapshot,m.started_at,m.finished_at,f.round_number
FROM fixtures f
JOIN teams ht ON ht.id=f.home_team_id AND ht.world_id=f.world_id
JOIN teams at ON at.id=f.away_team_id AND at.world_id=f.world_id
LEFT JOIN matches m ON m.fixture_id=f.id AND m.world_id=f.world_id
"""


def _fixture_dto(row: tuple[Any, ...]) -> dict[str, object]:
    match = None
    if row[13] is not None:
        snapshot = row[19] if isinstance(row[19], dict) else {}
        match = {
            "id": row[13],
            "status": row[14],
            "home_points": row[15],
            "away_points": row[16],
            "period": row[17],
            "game_clock_remaining_seconds": snapshot.get("clock"),
            "event_sequence": row[18],
            "started_at": row[20],
            "finished_at": row[21],
        }
    return {
        "id": row[0],
        "competition_id": WORLD_ID,
        "season_id": row[1],
        "stage": row[2],
        "status": row[3],
        "tipoff_at": row[4],
        "round_number": row[22],
        "home_team": {
            "id": row[5], "name": row[6], "abbreviation": row[7], "logo_path": row[8]
        },
        "away_team": {
            "id": row[9], "name": row[10], "abbreviation": row[11], "logo_path": row[12]
        },
        "match": match,
    }


def _fixtures(handler: RequestHandler, query: dict[str, list[str]]) -> None:
    limit = _integer(query, "limit", 50, 1, 100)
    clauses, params = _fixture_filters(query)
    cursor = _cursor(query)
    if cursor:
        try:
            cursor_time = datetime.fromisoformat(cursor[0])
        except ValueError as error:
            raise ApiError(400, "invalid_cursor", "cursor is invalid") from error
        clauses.append("(f.tipoff_utc,f.id) > (%s,%s)")
        params.extend((cursor_time, cursor[1]))
    with connect() as connection, connection.cursor() as db_cursor:
        db_cursor.execute(
            FIXTURE_SELECT
            + " WHERE " + " AND ".join(clauses)
            + " ORDER BY f.tipoff_utc,f.id LIMIT %s",
            (*params, limit + 1),
        )
        rows = db_cursor.fetchall()
    handler.send_json(200, {
        "data": [_fixture_dto(row) for row in rows[:limit]],
        "pagination": {
            "limit": limit,
            "next_cursor": (
                _encode_cursor(rows[limit - 1][4].isoformat(), rows[limit - 1][0])
                if len(rows) > limit else None
            ),
        },
    })


def _matches(handler: RequestHandler, query: dict[str, list[str]]) -> None:
    clauses, params = _fixture_filters(query)
    clauses.append("m.id IS NOT NULL")
    cursor = _cursor(query)
    if cursor:
        try:
            cursor_time = datetime.fromisoformat(cursor[0])
        except ValueError as error:
            raise ApiError(400, "invalid_cursor", "cursor is invalid") from error
        clauses.append("(f.tipoff_utc,f.id) > (%s,%s)")
        params.extend((cursor_time, cursor[1]))
    limit = _integer(query, "limit", 50, 1, 100)
    with connect() as connection, connection.cursor() as db_cursor:
        db_cursor.execute(
            FIXTURE_SELECT
            + " WHERE " + " AND ".join(clauses)
            + " ORDER BY f.tipoff_utc,f.id LIMIT %s",
            (*params, limit + 1),
        )
        rows = db_cursor.fetchall()
    handler.send_json(200, {
        "data": [_fixture_dto(row) for row in rows[:limit]],
        "pagination": {
            "limit": limit,
            "next_cursor": (
                _encode_cursor(rows[limit - 1][4].isoformat(), rows[limit - 1][0])
                if len(rows) > limit else None
            ),
        },
    })


def _standings(handler: RequestHandler, query: dict[str, list[str]]) -> None:
    season_id = _one(query, "season_id")
    conference = _one(query, "conference").lower()
    if conference and conference not in {"east", "west"}:
        raise ApiError(400, "invalid_parameter", "conference must be east or west")
    with connect() as connection, connection.cursor() as cursor:
        if not season_id:
            season_id = _current_season(cursor) or ""
        if not season_id:
            handler.send_json(200, {"season_id": None, "data": []})
            return
        clauses = ["s.world_id=%s", "s.season_id=%s"]
        params: list[object] = [WORLD_ID, season_id]
        if conference:
            clauses.append("lower(t.conference)=%s")
            params.append(conference)
        cursor.execute(
            f"""
            WITH scoped AS (
                SELECT s.team_id,t.display_name,t.conference,t.division,
                       t.abbreviation,t.logo_path,s.wins,s.losses,
                       s.points_for,s.points_against,
                       row_number() OVER (
                           PARTITION BY lower(t.conference)
                           ORDER BY s.wins DESC,
                                    (s.points_for-s.points_against) DESC,
                                    s.points_for DESC,s.team_id
                       ) AS conference_rank,
                       first_value(s.wins) OVER (
                           PARTITION BY lower(t.conference)
                           ORDER BY s.wins DESC,
                                    (s.points_for-s.points_against) DESC,
                                    s.points_for DESC,s.team_id
                       ) AS leader_wins,
                       first_value(s.losses) OVER (
                           PARTITION BY lower(t.conference)
                           ORDER BY s.wins DESC,
                                    (s.points_for-s.points_against) DESC,
                                    s.points_for DESC,s.team_id
                       ) AS leader_losses
                FROM standings s
                JOIN teams t ON t.id=s.team_id AND t.world_id=s.world_id
                WHERE {' AND '.join(clauses)}
            )
            SELECT team_id,display_name,conference,division,abbreviation,logo_path,
                   wins,losses,points_for,points_against,conference_rank,
                   CASE WHEN wins+losses=0 THEN NULL
                        ELSE round(wins::numeric/(wins+losses),3) END,
                   (points_for-points_against),
                   CASE WHEN leader_wins IS NULL THEN NULL
                        ELSE ((leader_wins-wins)+(losses-leader_losses))/2.0 END
            FROM scoped
            ORDER BY lower(conference),conference_rank
            """,
            params,
        )
        rows = cursor.fetchall()
    handler.send_json(200, {
        "competition_id": WORLD_ID,
        "season_id": season_id,
        "ranking_basis": ["wins", "point_differential", "points_for", "team_id"],
        "data": [{
            "team": {
                "id": row[0], "name": row[1], "conference": row[2],
                "division": row[3], "abbreviation": row[4], "logo_path": row[5],
            },
            "wins": row[6],
            "losses": row[7],
            "games_played": row[6] + row[7],
            "win_percentage": float(row[11]) if row[11] is not None else None,
            "points_for": row[8],
            "points_against": row[9],
            "point_differential": row[12],
            "conference_rank": row[10],
            "games_back": float(row[13]) if row[13] is not None else None,
        } for row in rows]
    })


def _teams(handler: RequestHandler, query: dict[str, list[str]]) -> None:
    limit = _integer(query, "limit", 50, 1, 100)
    search = _one(query, "q").strip()
    conference = _one(query, "conference").lower()
    if conference and conference not in {"east", "west"}:
        raise ApiError(400, "invalid_parameter", "conference must be east or west")
    after = _one(query, "cursor")
    clauses = ["t.world_id=%s"]
    params: list[object] = [WORLD_ID]
    if search:
        clauses.append("(t.display_name ILIKE %s OR t.abbreviation ILIKE %s)")
        params.extend((f"%{search}%", f"%{search}%"))
    if conference:
        clauses.append("lower(t.conference)=%s")
        params.append(conference)
    if after:
        clauses.append("t.id > %s")
        params.append(after)
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT t.id,t.display_name,t.abbreviation,t.conference,t.division,
                   t.venue_timezone,t.logo_path,
                   COALESCE(s.wins,0),COALESCE(s.losses,0)
            FROM teams t
            LEFT JOIN standings s ON s.world_id=t.world_id AND s.team_id=t.id
                AND s.season_id=COALESCE(%s,(
                    SELECT season_id FROM fixtures WHERE world_id=t.world_id
                    GROUP BY season_id ORDER BY max(tipoff_utc) DESC LIMIT 1
                ))
            WHERE {' AND '.join(clauses)}
            ORDER BY t.id LIMIT %s
            """,
            ( _one(query, "season_id") or None, *params, limit + 1),
        )
        rows = cursor.fetchall()
    handler.send_json(200, {
        "data": [{
            "id": row[0], "name": row[1], "abbreviation": row[2],
            "conference": row[3], "division": row[4],
            "venue": {"name": None, "timezone": row[5]},
            "logo_path": row[6], "wins": row[7], "losses": row[8],
        } for row in rows[:limit]],
        "pagination": {
            "limit": limit,
            "next_cursor": rows[limit - 1][0] if len(rows) > limit else None,
        },
    })


def _team(handler: RequestHandler, team_id: str, query: dict[str, list[str]]) -> None:
    season_id = _one(query, "season_id")
    with connect() as connection, connection.cursor() as cursor:
        if not season_id:
            season_id = _current_season(cursor) or ""
        cursor.execute(
            """
            SELECT id,display_name,abbreviation,conference,division,
                   venue_timezone,logo_path,nba_team_id
            FROM teams WHERE id=%s AND world_id=%s
            """,
            (team_id, WORLD_ID),
        )
        team = cursor.fetchone()
        if team is None:
            raise ApiError(404, "team_not_found", "Team not found")
        cursor.execute(
            """
            SELECT r.player_id,p.display_name,n.position,r.starter,r.roster_order,
                   r.two_way,r.availability_status,p.profile
            FROM rosters r
            JOIN players p ON p.id=r.player_id
            LEFT JOIN nba_players n ON n.player_id=r.player_id
            WHERE r.world_id=%s AND r.season_id=%s AND r.team_id=%s
            ORDER BY r.roster_order,p.display_name
            """,
            (WORLD_ID, season_id, team_id),
        )
        roster = cursor.fetchall()
        cursor.execute(
            """
            SELECT wins,losses,points_for,points_against
            FROM standings WHERE world_id=%s AND season_id=%s AND team_id=%s
            """,
            (WORLD_ID, season_id, team_id),
        )
        standing = cursor.fetchone()
        cursor.execute(
            """
            SELECT f.id,f.tipoff_utc,f.home_team_id,ht.display_name,
                   f.away_team_id,at.display_name,m.home_points,m.away_points,
                   m.status,m.finished_at
            FROM fixtures f
            JOIN matches m ON m.fixture_id=f.id
            JOIN teams ht ON ht.id=f.home_team_id
            JOIN teams at ON at.id=f.away_team_id
            WHERE f.world_id=%s AND f.season_id=%s AND m.status='finished'
              AND (f.home_team_id=%s OR f.away_team_id=%s)
            ORDER BY m.finished_at DESC NULLS LAST,f.tipoff_utc DESC
            LIMIT 5
            """,
            (WORLD_ID, season_id, team_id, team_id),
        )
        recent = cursor.fetchall()
        cursor.execute(
            """
            SELECT count(*),sum(m.home_points+m.away_points)
            FROM fixtures f JOIN matches m ON m.fixture_id=f.id
            WHERE f.world_id=%s AND f.season_id=%s
              AND m.status='finished'
              AND (f.home_team_id=%s OR f.away_team_id=%s)
            """,
            (WORLD_ID, season_id, team_id, team_id),
        )
        totals = cursor.fetchone()
    handler.send_json(200, {
        "team": {
            "id": team[0], "name": team[1], "abbreviation": team[2],
            "conference": team[3], "division": team[4],
            "venue": {"name": None, "timezone": team[5]},
            "logo_path": team[6], "historical_team_id": team[7],
        },
        "season_id": season_id or None,
        "season_statistics": ({
            "wins": standing[0], "losses": standing[1],
            "points_for": standing[2], "points_against": standing[3],
        } if standing else None),
        "roster": [{
            "id": row[0], "name": row[1], "position": row[2],
            "starter": row[3], "roster_order": row[4], "two_way": row[5],
            "availability": row[6],
            "simulation_attributes": _attributes(row[7]),
            "statistics_source": "simulation_world",
        } for row in roster],
        "recent_results": [{
            "fixture_id": row[0], "tipoff_at": row[1],
            "home_team": {"id": row[2], "name": row[3]},
            "away_team": {"id": row[4], "name": row[5]},
            "home_points": row[6], "away_points": row[7],
            "status": row[8], "finished_at": row[9],
        } for row in recent],
        "season_game_count": totals[0] if totals else 0,
    })


def _attributes(profile: object) -> dict[str, int | float]:
    if not isinstance(profile, dict):
        return {}
    allowed = {
        "rim_shooting", "midrange_shooting", "three_point_shooting",
        "free_throw_shooting", "ball_handling", "passing",
        "offensive_rebounding", "defensive_rebounding", "defense",
        "perimeter_defense", "interior_defense", "stamina", "usage",
    }
    return {
        key: value
        for key, value in profile.items()
        if key in allowed
        and isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    }


def _players(handler: RequestHandler, query: dict[str, list[str]]) -> None:
    limit = _integer(query, "limit", 50, 1, 100)
    season_id = _one(query, "season_id")
    search = _one(query, "q").strip()
    after = _one(query, "cursor")
    clauses = ["r.world_id=%s"]
    params: list[object] = [WORLD_ID]
    if season_id:
        clauses.append("r.season_id=%s")
        params.append(season_id)
    if search:
        clauses.append("p.display_name ILIKE %s")
        params.append(f"%{search}%")
    if after:
        clauses.append("(p.display_name,p.id)>(%s,%s)")
        try:
            decoded = json.loads(base64.urlsafe_b64decode(
                (after + "=" * (-len(after) % 4)).encode()
            ).decode())
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ApiError(400, "invalid_cursor", "cursor is invalid") from error
        if not isinstance(decoded, list) or len(decoded) != 2:
            raise ApiError(400, "invalid_cursor", "cursor is invalid")
        name, player_id = decoded
        if not isinstance(name, str) or not isinstance(player_id, str):
            raise ApiError(400, "invalid_cursor", "cursor is invalid")
        params.extend((name, player_id))
    with connect() as connection, connection.cursor() as cursor:
        if not season_id:
            season_id = _current_season(cursor) or ""
            if season_id:
                clauses.insert(1, "r.season_id=%s")
                params.insert(1, season_id)
        cursor.execute(
            f"""
            SELECT DISTINCT p.id,p.display_name,n.position,r.team_id,t.display_name,
                   r.availability_status,p.profile
            FROM rosters r
            JOIN players p ON p.id=r.player_id
            JOIN teams t ON t.id=r.team_id AND t.world_id=r.world_id
            LEFT JOIN nba_players n ON n.player_id=p.id
            WHERE {' AND '.join(clauses)}
            ORDER BY p.display_name,p.id LIMIT %s
            """,
            (*params, limit + 1),
        )
        rows = cursor.fetchall()
    handler.send_json(200, {
        "season_id": season_id or None,
        "statistics_source": "simulation_world",
        "data": [{
            "id": row[0], "name": row[1], "position": row[2],
            "team": {"id": row[3], "name": row[4]},
            "availability": row[5], "simulation_attributes": _attributes(row[6]),
        } for row in rows[:limit]],
        "pagination": {
            "limit": limit,
            "next_cursor": (
                _encode_cursor(rows[limit - 1][1], rows[limit - 1][0])
                if len(rows) > limit else None
            ),
        },
    })


def _player(
    handler: RequestHandler, player_id: str, query: dict[str, list[str]]
) -> None:
    season_id = _one(query, "season_id")
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT p.id,p.display_name,n.position,n.height_inches,n.weight_pounds,
                   n.birth_date,n.country,p.profile,
                   r.team_id,t.display_name,r.availability_status,r.two_way,
                   r.season_id
            FROM players p
            LEFT JOIN nba_players n ON n.player_id=p.id
            LEFT JOIN LATERAL (
                SELECT r.team_id,r.availability_status,r.two_way,r.season_id
                FROM rosters r
                WHERE r.world_id=%s AND r.player_id=p.id
                  AND (%s='' OR r.season_id=%s)
                ORDER BY r.season_id DESC LIMIT 1
            ) r ON TRUE
            LEFT JOIN teams t ON t.id=r.team_id AND t.world_id=%s
            WHERE p.id=%s
            """,
            (WORLD_ID, season_id, season_id, WORLD_ID, player_id),
        )
        row = cursor.fetchone()
        if row is None:
            cursor.execute(
                """
                SELECT player_id,display_name,position,height_inches,weight_pounds,
                       birth_date,country
                FROM nba_players WHERE player_id=%s
                """,
                (player_id,),
            )
            historical = cursor.fetchone()
            if historical is None:
                raise ApiError(404, "player_not_found", "Player not found")
            row = (
                historical[0], historical[1], historical[2], historical[3],
                historical[4], historical[5], historical[6], {},
                None, None, None, None, None,
            )
        selected_season = season_id or (row[12] or "")
        cursor.execute(
            """
            SELECT count(*),sum(points),sum(rebounds),sum(assists),
                   sum(field_goals_made),sum(field_goals_attempted),
                   sum(three_pointers_made),sum(three_pointers_attempted),
                   sum(free_throws_made),sum(free_throws_attempted),
                   sum(minutes_seconds),sum(turnovers),sum(personal_fouls)
            FROM player_box_scores b
            JOIN matches m ON m.id=b.match_id AND m.world_id=b.world_id
            JOIN fixtures f ON f.id=m.fixture_id
            WHERE b.world_id=%s AND b.player_id=%s AND f.season_id=%s
            """,
            (WORLD_ID, player_id, selected_season),
        )
        season_stats = cursor.fetchone()
    handler.send_json(200, {
        "id": row[0], "name": row[1], "position": row[2],
        "height_inches": row[3], "weight_pounds": row[4],
        "birth_date": row[5], "country": row[6],
        "team": ({"id": row[8], "name": row[9]} if row[8] else None),
        "availability": row[10],
        "two_way": row[11],
        "season_id": selected_season or None,
        "simulation_attributes": _attributes(row[7]),
        "simulation_statistics": _aggregate_stats(season_stats),
        "historical_source": "nba_players reference data; not current simulation state",
        "statistics_source": "simulation_world",
    })


def _aggregate_stats(row: tuple[Any, ...] | None) -> dict[str, object] | None:
    if row is None or row[0] is None:
        return None
    games = row[0]
    return {
        "games_played": games, "points": row[1] or 0, "rebounds": row[2] or 0,
        "assists": row[3] or 0, "field_goals_made": row[4] or 0,
        "field_goals_attempted": row[5] or 0,
        "three_pointers_made": row[6] or 0,
        "three_pointers_attempted": row[7] or 0,
        "free_throws_made": row[8] or 0,
        "free_throws_attempted": row[9] or 0,
        "minutes_seconds": row[10] or 0, "turnovers": row[11] or 0,
        "personal_fouls": row[12] or 0,
    }


def _player_games(
    handler: RequestHandler, player_id: str, query: dict[str, list[str]]
) -> None:
    limit = _integer(query, "limit", 25, 1, 100)
    season_id = _one(query, "season_id")
    after = _one(query, "cursor")
    decoded_cursor: tuple[datetime, str] | None = None
    if after:
        try:
            decoded = json.loads(base64.urlsafe_b64decode(
                (after + "=" * (-len(after) % 4)).encode()
            ).decode())
            if not isinstance(decoded, list) or len(decoded) != 2:
                raise ValueError
            decoded_cursor = (datetime.fromisoformat(decoded[0]), decoded[1])
            if not isinstance(decoded[1], str):
                raise ValueError
        except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ApiError(400, "invalid_cursor", "cursor is invalid") from error
    with connect() as connection, connection.cursor() as cursor:
        clauses = ["b.world_id=%s", "b.player_id=%s"]
        params: list[object] = [WORLD_ID, player_id]
        if season_id:
            clauses.append("f.season_id=%s")
            params.append(season_id)
        if decoded_cursor:
            clauses.append("(f.tipoff_utc,m.id)<(%s,%s)")
            params.extend(decoded_cursor)
        cursor.execute(
            f"""
            SELECT m.id,f.season_id,f.tipoff_utc,f.home_team_id,f.away_team_id,
                   m.home_points,m.away_points,m.status,m.event_sequence,
                   b.team_id,b.points,b.field_goals_made,b.field_goals_attempted,
                   b.three_pointers_made,b.three_pointers_attempted,
                   b.free_throws_made,b.free_throws_attempted,b.rebounds,b.assists,
                   b.turnovers,b.minutes_seconds,b.personal_fouls
            FROM player_box_scores b
            JOIN matches m ON m.id=b.match_id AND m.world_id=b.world_id
            JOIN fixtures f ON f.id=m.fixture_id
            WHERE {' AND '.join(clauses)}
            ORDER BY f.tipoff_utc DESC,m.id DESC LIMIT %s
            """,
            (*params, limit + 1),
        )
        rows = cursor.fetchall()
    handler.send_json(200, {
        "player_id": player_id, "season_id": season_id or None,
        "statistics_source": "simulation_world",
        "data": [{
            "match_id": row[0], "season_id": row[1], "tipoff_at": row[2],
            "home_team_id": row[3], "away_team_id": row[4],
            "home_points": row[5], "away_points": row[6],
            "match_status": row[7], "event_sequence": row[8],
            "team_id": row[9], "points": row[10],
            "field_goals_made": row[11], "field_goals_attempted": row[12],
            "three_pointers_made": row[13], "three_pointers_attempted": row[14],
            "free_throws_made": row[15], "free_throws_attempted": row[16],
            "rebounds": row[17], "assists": row[18], "turnovers": row[19],
            "minutes_seconds": row[20], "personal_fouls": row[21],
        } for row in rows[:limit]],
        "pagination": {
            "limit": limit,
            "next_cursor": (
                _encode_cursor(rows[limit - 1][2].isoformat(), rows[limit - 1][0])
                if len(rows) > limit else None
            ),
        },
    })


def _player_history(
    handler: RequestHandler, player_id: str, query: dict[str, list[str]]
) -> None:
    limit = _integer(query, "limit", 25, 1, 100)
    after = _one(query, "cursor")
    cursor_value: tuple[int, str] | None = None
    if after:
        try:
            decoded = json.loads(base64.urlsafe_b64decode(
                (after + "=" * (-len(after) % 4)).encode()
            ).decode())
            if not isinstance(decoded, list) or len(decoded) != 2:
                raise ValueError
            season = int(decoded[0])
            if not isinstance(decoded[1], str):
                raise ValueError
            cursor_value = (season, decoded[1])
        except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ApiError(400, "invalid_cursor", "cursor is invalid") from error
    with connect() as connection, connection.cursor() as cursor:
        clauses = ["player_id=%s"]
        params: list[object] = [player_id]
        if cursor_value:
            clauses.append("(season,season_type)>(%s,%s)")
            params.extend(cursor_value)
        cursor.execute(
            f"""
            SELECT season,season_type,team_id,age,gp,min,stats,source
            FROM nba_player_seasons
            WHERE {' AND '.join(clauses)}
            ORDER BY season,season_type LIMIT %s
            """,
            (*params, limit + 1),
        )
        rows = cursor.fetchall()
    handler.send_json(200, {
        "player_id": player_id,
        "source": "historical_nba_source",
        "is_simulation_data": False,
        "data": [{
            "season": row[0], "season_type": row[1], "team_id": row[2],
            "age": row[3], "games_played": row[4], "minutes": row[5],
            "statistics": _historical_stats(row[6]), "source": row[7],
        } for row in rows[:limit]],
        "pagination": {
            "limit": limit,
            "next_cursor": (
                _encode_cursor(rows[limit - 1][0], rows[limit - 1][1])
                if len(rows) > limit else None
            ),
        },
    })


def _historical_stats(value: object) -> dict[str, int | float]:
    if not isinstance(value, dict):
        return {}
    return {
        key: item
        for key, item in value.items()
        if isinstance(key, str)
        and isinstance(item, (int, float))
        and not isinstance(item, bool)
        and math.isfinite(item)
    }


def _match(handler: RequestHandler, match_id: str) -> None:
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            FIXTURE_SELECT + " WHERE f.world_id=%s AND (m.id=%s OR f.id=%s)",
            (WORLD_ID, match_id, match_id),
        )
        row = cursor.fetchone()
        if row is not None:
            event_match_id = row[13] or row[0]
            cursor.execute(
                """
                SELECT e.period,
                       COALESCE(sum(e.points) FILTER (
                           WHERE e.team_id=f.home_team_id
                       ),0),
                       COALESCE(sum(e.points) FILTER (
                           WHERE e.team_id=f.away_team_id
                       ),0)
                FROM match_events e
                JOIN matches m ON m.id=e.match_id AND m.world_id=e.world_id
                JOIN fixtures f ON f.id=m.fixture_id AND f.world_id=m.world_id
                WHERE e.world_id=%s AND e.match_id=%s
                GROUP BY e.period ORDER BY e.period
                """,
                (WORLD_ID, event_match_id),
            )
            period_rows = cursor.fetchall()
        else:
            period_rows = []
    if row is None:
        raise ApiError(404, "match_not_found", "Match not found")
    fixture = _fixture_dto(row)
    match = fixture["match"] or {
        "id": fixture["id"],
        "status": fixture["status"],
        "home_points": None,
        "away_points": None,
        "period": 0,
        "game_clock_remaining_seconds": None,
        "event_sequence": 0,
        "started_at": None,
        "finished_at": None,
    }
    if not isinstance(match, dict):
        raise ApiError(404, "match_not_found", "Match not found")
    handler.send_json(200, {
        "schema_version": 1,
        "match": {
            **match,
            "fixture_id": fixture["id"],
            "competition_id": fixture["competition_id"],
            "season_id": fixture["season_id"],
            "stage": fixture["stage"],
            "round_number": fixture["round_number"],
            "tipoff_at": fixture["tipoff_at"],
            "home_team": fixture["home_team"],
            "away_team": fixture["away_team"],
            "active_lineups": (
                row[19].get("active_lineups", {})
                if isinstance(row[19], dict) else {}
            ),
            "period_scores": [{
                "period": period[0], "home_points": period[1], "away_points": period[2]
            } for period in period_rows],
        },
    })


def _box_score(handler: RequestHandler, match_id: str) -> None:
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT event_sequence FROM matches WHERE id=%s AND world_id=%s",
            (match_id, WORLD_ID),
        )
        match = cursor.fetchone()
        if match is None:
            raise ApiError(404, "match_not_found", "Match not found")
        cursor.execute(
            """
            SELECT b.player_id,p.display_name,n.position,b.team_id,t.display_name,
                   b.points,b.field_goals_made,b.field_goals_attempted,
                   b.three_pointers_made,b.three_pointers_attempted,
                   b.free_throws_made,b.free_throws_attempted,b.rebounds,b.assists,
                   b.turnovers,b.minutes_seconds,b.personal_fouls
            FROM player_box_scores b
            JOIN players p ON p.id=b.player_id
            LEFT JOIN nba_players n ON n.player_id=b.player_id
            JOIN teams t ON t.id=b.team_id AND t.world_id=b.world_id
            WHERE b.world_id=%s AND b.match_id=%s
            ORDER BY t.display_name,p.display_name,b.player_id
            """,
            (WORLD_ID, match_id),
        )
        rows = cursor.fetchall()
    handler.send_json(200, {
        "match_id": match_id,
        "event_sequence": match[0],
        "statistics_source": "simulation_world",
        "data": [{
            "player_id": row[0], "player_name": row[1], "position": row[2],
            "team_id": row[3], "team_name": row[4], "points": row[5],
            "field_goals_made": row[6], "field_goals_attempted": row[7],
            "three_pointers_made": row[8], "three_pointers_attempted": row[9],
            "free_throws_made": row[10], "free_throws_attempted": row[11],
            "rebounds": row[12], "assists": row[13], "turnovers": row[14],
            "minutes_seconds": row[15], "personal_fouls": row[16],
        } for row in rows],
    })


def _match_events(
    handler: RequestHandler, match_id: str, query: dict[str, list[str]]
) -> None:
    after = _integer(query, "after", 0, 0, 2**63 - 1)
    limit = _integer(query, "limit", 100, 1, 500)
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT event_sequence FROM matches WHERE id=%s AND world_id=%s",
            (match_id, WORLD_ID),
        )
        match = cursor.fetchone()
        if match is None:
            raise ApiError(404, "match_not_found", "Match not found")
        if after > match[0]:
            raise ApiError(409, "cursor_ahead", "Event cursor is ahead of the match")
        cursor.execute(
            """
            SELECT sequence,event_id,event_type,period,game_clock_remaining_seconds,
                   team_id,player_id,points,details,committed_at
            FROM match_events
            WHERE world_id=%s AND match_id=%s AND sequence>%s
            ORDER BY sequence LIMIT %s
            """,
            (WORLD_ID, match_id, after, limit + 1),
        )
        rows = cursor.fetchall()
    if rows and int(rows[0][0]) != after + 1:
        raise ApiError(
            409,
            "sequence_gap",
            "Event history has a gap; fetch a fresh match snapshot",
        )
    if any(
        int(current[0]) != int(previous[0]) + 1
        for previous, current in zip(rows, rows[1:], strict=False)
    ):
        raise ApiError(
            409,
            "sequence_gap",
            "Event history has a gap; fetch a fresh match snapshot",
        )
    if not rows and after < int(match[0]):
        raise ApiError(
            409,
            "sequence_gap",
            "Event history has a gap; fetch a fresh match snapshot",
        )
    from basketball_sim.runtime.event_stream import _public_event

    events = [{
        **_public_event(row[:9]),
        "occurred_at": row[9],
    } for row in rows[:limit]]
    handler.send_json(200, {
        "match_id": match_id, "data": events,
        "pagination": {
            "limit": limit,
            "next_cursor": rows[limit - 1][0] if len(rows) > limit else None,
            "current_sequence": match[0],
        },
    })


def _world_activity(handler: RequestHandler, query: dict[str, list[str]]) -> None:
    limit = _integer(query, "limit", 50, 1, 100)
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT COALESCE(max(id),0) FROM world_activity WHERE world_id=%s",
            (WORLD_ID,),
        )
        cursor_row = cursor.fetchone()
        current_cursor = int(cursor_row[0]) if cursor_row else 0
        if "after" in query:
            after = _integer(query, "after", 0, 0, 2**63 - 1)
            cursor.execute(
                """
                SELECT id,activity_type,match_id,match_event_id,match_sequence,
                       occurred_at,payload
                FROM world_activity
                WHERE world_id=%s AND id>%s
                ORDER BY id LIMIT %s
                """,
                (WORLD_ID, after, limit + 1),
            )
            rows = cursor.fetchall()
        else:
            cursor.execute(
                """
                SELECT id,activity_type,match_id,match_event_id,match_sequence,
                       occurred_at,payload
                FROM world_activity
                WHERE world_id=%s AND id<=%s
                ORDER BY id DESC LIMIT %s
                """,
                (WORLD_ID, current_cursor, limit + 1),
            )
            rows = list(reversed(cursor.fetchall()))
    has_more = len(rows) > limit
    selected = rows[-limit:] if "after" not in query else rows[:limit]
    handler.send_json(200, {
        "data": [{
            "id": row[0], "type": row[1], "match_id": row[2],
            "event_id": row[3], "match_sequence": row[4],
            "occurred_at": row[5], "payload": row[6],
        } for row in selected],
        "stream_cursor": current_cursor,
        "pagination": {
            "limit": limit,
            "next_cursor": (
                selected[-1][0] if has_more and selected else None
            ),
        },
    })
