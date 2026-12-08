"""Read-only observation API for committed simulation state."""

from __future__ import annotations

import json
import mimetypes
import os
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import psycopg

from basketball_sim.runtime.database import connect

WORLD_ID = os.environ.get("BASKETBALL_SIM_WORLD_ID", "fictional-nba-world-1")


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: object) -> None:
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
    server_version = "BasketballSimObserver/0.1"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path == "/":
            public_root = Path(__file__).resolve().parents[3] / "frontend" / "public" / "index.html"
            body = public_root.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/health":
            json_response(self, 200, {"status": "alive"})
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
                json_response(self, 503, {"status": "degraded", "error": str(error)})
                return
            if row is None:
                json_response(self, 503, {"status": "not_initialized"})
                return
            heartbeat_at = row[2]
            fresh = (
                heartbeat_at is not None
                and (datetime.now(heartbeat_at.tzinfo) - heartbeat_at).total_seconds() < 10
            )
            status = "ready" if row[0] == "running" and fresh and row[3] > 0 else "degraded"
            json_response(self, 200 if status == "ready" else 503, {
                "status": status,
                "world_time": row[1].isoformat(),
                "last_runtime_heartbeat": heartbeat_at.isoformat() if heartbeat_at else None,
                "match_workers": row[3],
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

def main() -> None:
    host = os.environ.get("BASKETBALL_SIM_API_HOST", "127.0.0.1")
    port = int(os.environ.get("BASKETBALL_SIM_API_PORT", "8080"))
    server = ThreadingHTTPServer((host, port), Handler)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
