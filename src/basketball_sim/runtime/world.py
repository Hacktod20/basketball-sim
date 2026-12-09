"""PostgreSQL-backed world coordinator and independently scheduled match workers."""

from __future__ import annotations

import hashlib
import json
import os
import signal
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg

from basketball_sim.data.fictional_seed import fictional_exhibition_inputs
from basketball_sim.domain.match import (
    ENGINE_VERSION as BASELINE_ENGINE_VERSION,
)
from basketball_sim.domain.match import (
    PROTOTYPE_RULESET,
    MatchEvent,
    MatchInputs,
    MatchProgress,
    MatchSession,
    PlayerBoxScore,
    PlayerProfile,
    TeamProfile,
)
from basketball_sim.domain.spatial import (
    ENGINE_VERSION,
    LEGACY_ENGINE_VERSION,
    PREVIOUS_ENGINE_VERSION,
    SpatialMatchSession,
)
from basketball_sim.league import nba_team_seed
from basketball_sim.runtime.database import connect, database_url, migrate
from basketball_sim.runtime.nba_sync import TEAM_IDS
from basketball_sim.schedule import generate_regular_season

WORLD_ID = os.environ.get("BASKETBALL_SIM_WORLD_ID", "fictional-nba-world-1")
SEASON_ID = os.environ.get("BASKETBALL_SIM_SEASON_ID", "fictional-nba-2026-27")
PROCESS_ID = os.environ.get("BASKETBALL_SIM_PROCESS_ID", str(uuid.uuid4()))
LEASE_SECONDS = int(os.environ.get("BASKETBALL_SIM_LEASE_SECONDS", "120"))
POLL_SECONDS = float(os.environ.get("BASKETBALL_SIM_POLL_SECONDS", "0.5"))
TIME_SCALE = float(os.environ.get("BASKETBALL_SIM_TIME_SCALE", "1"))
INTERROUND_BREAK_SECONDS = int(
    os.environ.get("BASKETBALL_SIM_INTERROUND_BREAK_SECONDS", "600")
)
HEARTBEAT_INTERVAL_SECONDS = 5.0
_running = True


def _next_step_delay(progress: MatchProgress) -> float:
    if TIME_SCALE <= 0:
        raise ValueError("BASKETBALL_SIM_TIME_SCALE must be positive")
    return max(1.0, progress.game_seconds_elapsed / TIME_SCALE)


def _stop(_signum: int, _frame: object) -> None:
    global _running
    _running = False


def install_signal_handlers() -> None:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)


def heartbeat(role: str, status: str, detail: str | None = None) -> None:
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO runtime_heartbeat(process_id,world_id,role,status,detail,updated_at)
            VALUES (%s,%s,%s,%s,%s,now())
            ON CONFLICT (process_id) DO UPDATE SET
                role=EXCLUDED.role,status=EXCLUDED.status,
                detail=EXCLUDED.detail,updated_at=now()
            """,
            (PROCESS_ID, WORLD_ID, role, status, detail),
        )


def _profile_for_team(team_id: str) -> TeamProfile:
    """Load the latest real roster, falling back to the explicit fictional seed."""
    with connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT t.display_name,p.id,p.display_name,p.profile,r.starter
                FROM rosters r
                JOIN teams t ON t.id=r.team_id AND t.world_id=r.world_id
                JOIN players p ON p.id=r.player_id
                WHERE r.world_id=%s AND r.team_id=%s
                  AND r.season_id=%s
                ORDER BY r.roster_order
                """,
                (WORLD_ID, team_id, SEASON_ID),
            )
            roster_rows = cursor.fetchall()
    if len(roster_rows) >= 5:
        display_name = str(roster_rows[0][0])
        real_players: list[PlayerProfile] = []
        starter_ids: list[str] = []
        for _team_name, player_id, player_name, raw_profile, starter in roster_rows:
            profile = raw_profile if isinstance(raw_profile, dict) else json.loads(raw_profile)
            profile.setdefault("id", str(player_id))
            profile.setdefault("name", str(player_name))
            real_players.append(PlayerProfile(**profile))
            if starter:
                starter_ids.append(str(player_id))
        if len(starter_ids) != 5:
            starter_ids = [
                player.id
                for player in sorted(
                    real_players,
                    key=lambda player: player.usage,
                    reverse=True,
                )[:5]
            ]
        three_point_tendency = round(
            sum(player.three_point_shooting for player in real_players)
            / len(real_players)
        )
        return TeamProfile(
            id=team_id,
            display_name=display_name,
            players=tuple(real_players),
            starting_five_ids=tuple(starter_ids),
            three_point_tendency=max(0, min(100, three_point_tendency)),
        )

    seed = int.from_bytes(hashlib.sha256(team_id.encode()).digest()[:8], "big")
    generated = fictional_exhibition_inputs(seed).home
    players = tuple(
        PlayerProfile(
            id=f"{team_id}-{player.id}",
            name=f"{player.name.rsplit(' ', 1)[0]} {team_id.upper()}",
            rim_shooting=player.rim_shooting,
            midrange_shooting=player.midrange_shooting,
            three_point_shooting=player.three_point_shooting,
            free_throw_shooting=player.free_throw_shooting,
            ball_handling=player.ball_handling,
            passing=player.passing,
            offensive_rebounding=player.offensive_rebounding,
            defensive_rebounding=player.defensive_rebounding,
            defense=player.defense,
            usage=player.usage,
            stamina=player.stamina,
            decision_making=player.decision_making,
        )
        for player in generated.players
    )
    return TeamProfile(
        id=team_id,
        display_name=f"Simulated {team_id.upper()}",
        players=players,
        starting_five_ids=tuple(
            f"{team_id}-{player_id}" for player_id in generated.starting_five_ids
        ),
        three_point_tendency=generated.three_point_tendency,
    )


def initialize_world() -> None:
    with psycopg.connect(database_url(), autocommit=True) as lock_connection:
        with lock_connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_lock(hashtextextended(%s,0))",
                ("basketball-sim:world-initialization",),
            )
        try:
            _initialize_world_locked()
        finally:
            with lock_connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_unlock(hashtextextended(%s,0))",
                    ("basketball-sim:world-initialization",),
                )


def _initialize_world_locked() -> None:
    """Create the initial fictional NBA-format season once."""
    migrate()
    now = datetime.now(UTC)
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
            (f"initialize:{WORLD_ID}",),
        )
        cursor.execute(
            """
            INSERT INTO worlds(id,status,world_time,engine_version,ruleset_version)
            VALUES (%s,'running',%s,%s,%s)
            ON CONFLICT (id) DO UPDATE SET
                status='running',
                engine_version=EXCLUDED.engine_version,
                ruleset_version=EXCLUDED.ruleset_version,
                updated_at=now()
            """,
            (WORLD_ID, now, ENGINE_VERSION, PROTOTYPE_RULESET),
        )

        for team in nba_team_seed():
            cursor.execute(
                """
                INSERT INTO teams(
                    id,world_id,display_name,conference,division,venue_timezone,
                    nba_team_id,abbreviation,logo_path
                )
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (id) DO UPDATE SET
                    display_name=EXCLUDED.display_name,
                    conference=EXCLUDED.conference,
                    division=EXCLUDED.division,
                    venue_timezone=EXCLUDED.venue_timezone,
                    nba_team_id=EXCLUDED.nba_team_id,
                    abbreviation=EXCLUDED.abbreviation,
                    logo_path=EXCLUDED.logo_path
                """,
                (
                    team.id,
                    WORLD_ID,
                    team.display_name,
                    team.conference.value,
                    team.division,
                    team.venue_timezone,
                    TEAM_IDS.get(team.id.upper()),
                    team.id.upper(),
                    f"/assets/nba/teams/{team.id}/primary.png",
                ),
            )
            profile = _profile_for_team(team.id)
            for order, player in enumerate(profile.players):
                cursor.execute(
                    """
                    INSERT INTO players(id,display_name,profile)
                    VALUES (%s,%s,%s::jsonb)
                    ON CONFLICT (id) DO NOTHING
                    """,
                    (player.id, player.name, json.dumps(asdict(player))),
                )
                cursor.execute(
                    """
                    INSERT INTO rosters(
                        world_id,season_id,team_id,player_id,roster_order,starter
                    ) VALUES (%s,%s,%s,%s,%s,%s)
                    ON CONFLICT DO NOTHING
                    """,
                    (
                        WORLD_ID,
                        SEASON_ID,
                        team.id,
                        player.id,
                        order,
                        player.id in profile.starting_five_ids,
                    ),
                )
            cursor.execute(
                """
                INSERT INTO standings(world_id,season_id,team_id)
                VALUES (%s,%s,%s) ON CONFLICT DO NOTHING
                """,
                (WORLD_ID, SEASON_ID, team.id),
            )

        cursor.execute(
            """
            SELECT count(*) FROM fixtures
            WHERE world_id=%s AND season_id=%s AND stage='regular_season'
            """,
            (WORLD_ID, SEASON_ID),
        )
        fixture_count_row = cursor.fetchone()
        if fixture_count_row is None:
            raise RuntimeError("Could not read the regular-season fixture count")
        fixture_count = fixture_count_row[0]
        cursor.execute(
            """
            SELECT count(*) FROM competition_rounds
            WHERE world_id=%s AND season_id=%s
            """,
            (WORLD_ID, SEASON_ID),
        )
        round_count_row = cursor.fetchone()
        if round_count_row is None:
            raise RuntimeError("Could not read the competition-round count")
        round_count = round_count_row[0]

        if fixture_count == 0 and round_count != 0:
            raise RuntimeError("Competition rounds exist without regular-season fixtures")
        if fixture_count == 0 or round_count == 0:
            schedule = generate_regular_season(
                nba_team_seed(),
                season_id=SEASON_ID,
                seed=f"{WORLD_ID}:{SEASON_ID}",
                start_date=(now + timedelta(days=1)).date(),
                end_date=(now + timedelta(days=240)).date(),
            )
            if fixture_count == 0:
                for fixture in schedule.fixtures:
                    cursor.execute(
                        """
                        INSERT INTO fixtures(
                            id,world_id,season_id,stage,home_team_id,away_team_id,
                            round_number,tipoff_utc,status
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'scheduled')
                        """,
                        (
                            fixture.id,
                            WORLD_ID,
                            SEASON_ID,
                            fixture.stage,
                            fixture.home_team_id,
                            fixture.away_team_id,
                            fixture.round_number,
                            fixture.tipoff_utc,
                        ),
                    )
            else:
                if fixture_count != len(schedule.fixtures):
                    raise RuntimeError(
                        "Existing regular-season fixtures do not match the generated season"
                    )
                for fixture in schedule.fixtures:
                    cursor.execute(
                        """
                        UPDATE fixtures SET round_number=%s
                        WHERE id=%s AND world_id=%s AND season_id=%s
                          AND stage='regular_season'
                        """,
                        (
                            fixture.round_number,
                            fixture.id,
                            WORLD_ID,
                            SEASON_ID,
                        ),
                    )
                    if cursor.rowcount != 1:
                        raise RuntimeError(
                            f"Could not assign a round to fixture {fixture.id}"
                        )

            for round_number in range(1, 83):
                cursor.execute(
                    """
                    INSERT INTO competition_rounds(
                        world_id,season_id,round_number,status,activated_at
                    ) VALUES (%s,%s,%s,%s,%s)
                    """,
                    (
                        WORLD_ID,
                        SEASON_ID,
                        round_number,
                        "active" if round_number == 1 else "queued",
                        now if round_number == 1 else None,
                    ),
                )


def claim_active_round_fixtures(
    worker_id: str,
    *,
    limit: int = 1,
) -> list[tuple[str, str, str]]:
    """Lease fixtures from the currently active virtual competition round."""
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            WITH due AS (
                SELECT f.id
                FROM fixtures f
                JOIN competition_rounds r
                  ON r.world_id=f.world_id
                 AND r.season_id=f.season_id
                 AND r.round_number=f.round_number
                WHERE f.world_id=%s AND f.status='scheduled'
                  AND r.status='active'
                ORDER BY f.round_number,f.id
                LIMIT %s
                FOR UPDATE OF f SKIP LOCKED
            )
            UPDATE fixtures f
            SET status='claimed',claimed_by=%s,claimed_at=now()
            FROM due
            WHERE f.id=due.id
            RETURNING f.id,f.home_team_id,f.away_team_id
            """,
            (WORLD_ID, limit, worker_id),
        )
        return [(row[0], row[1], row[2]) for row in cursor.fetchall()]


def advance_competition_round() -> bool:
    """Persist round completion and start the next round after its real-time break."""
    if INTERROUND_BREAK_SECONDS <= 0:
        raise ValueError("BASKETBALL_SIM_INTERROUND_BREAK_SECONDS must be positive")

    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT round_number,status,break_ends_at
            FROM competition_rounds
            WHERE world_id=%s AND season_id=%s
              AND status IN ('active','intermission')
            ORDER BY round_number DESC
            LIMIT 1
            FOR UPDATE
            """,
            (WORLD_ID, SEASON_ID),
        )
        current = cursor.fetchone()
        if current is None:
            return False

        round_number, status, break_ends_at = current
        if status == "active":
            cursor.execute(
                """
                SELECT count(*),count(*) FILTER (WHERE status='finished')
                FROM fixtures
                WHERE world_id=%s AND season_id=%s
                  AND round_number=%s AND stage='regular_season'
                """,
                (WORLD_ID, SEASON_ID, round_number),
            )
            fixture_counts = cursor.fetchone()
            if fixture_counts is None or fixture_counts[0] != 15:
                raise RuntimeError(
                    f"Active competition round {round_number} does not have 15 fixtures"
                )
            if fixture_counts[1] != fixture_counts[0]:
                return False
            cursor.execute(
                """
                UPDATE competition_rounds SET
                    status='intermission',
                    completed_at=now(),
                    break_ends_at=now()+(%s * interval '1 second')
                WHERE world_id=%s AND season_id=%s AND round_number=%s
                  AND status='active'
                """,
                (INTERROUND_BREAK_SECONDS, WORLD_ID, SEASON_ID, round_number),
            )
            return cursor.rowcount == 1

        if break_ends_at is None:
            raise RuntimeError(
                f"Competition round {round_number} has no inter-round deadline"
            )
        cursor.execute("SELECT now() >= %s", (break_ends_at,))
        break_elapsed = cursor.fetchone()
        if break_elapsed is None or not break_elapsed[0]:
            return False

        cursor.execute(
            """
            UPDATE competition_rounds SET status='completed'
            WHERE world_id=%s AND season_id=%s AND round_number=%s
              AND status='intermission'
            """,
            (WORLD_ID, SEASON_ID, round_number),
        )
        if cursor.rowcount != 1:
            return False
        cursor.execute(
            """
            SELECT round_number FROM competition_rounds
            WHERE world_id=%s AND season_id=%s AND status='queued'
              AND round_number>%s
            ORDER BY round_number
            LIMIT 1
            FOR UPDATE
            """,
            (WORLD_ID, SEASON_ID, round_number),
        )
        next_round = cursor.fetchone()
        if next_round is None:
            return True
        cursor.execute(
            """
            UPDATE competition_rounds SET status='active',activated_at=now()
            WHERE world_id=%s AND season_id=%s AND round_number=%s
              AND status='queued'
            """,
            (WORLD_ID, SEASON_ID, next_round[0]),
        )
        if cursor.rowcount != 1:
            raise RuntimeError(f"Could not activate competition round {next_round[0]}")
        return True


def claim_due_matches(worker_id: str, *, limit: int = 1) -> list[str]:
    """Lease matches whose next possession is due or whose worker lease expired."""
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            WITH due AS (
                SELECT id
                FROM matches
                WHERE world_id=%s AND status='running'
                  AND next_step_at<=now()
                  AND (claimed_by IS NULL
                       OR claimed_at < now() - (%s * interval '1 second'))
                ORDER BY next_step_at,id
                LIMIT %s
                FOR UPDATE SKIP LOCKED
            )
            UPDATE matches m
            SET claimed_by=%s,claimed_at=now()
            FROM due
            WHERE m.id=due.id
            RETURNING m.id
            """,
            (WORLD_ID, LEASE_SECONDS, limit, worker_id),
        )
        return [row[0] for row in cursor.fetchall()]


def _team_snapshot(team: TeamProfile) -> dict[str, Any]:
    return {
        "id": team.id,
        "display_name": team.display_name,
        "players": [asdict(player) for player in team.players],
        "starting_five_ids": list(team.starting_five_ids),
        "three_point_tendency": team.three_point_tendency,
    }


def _team_from_snapshot(value: dict[str, Any]) -> TeamProfile:
    return TeamProfile(
        id=value["id"],
        display_name=value["display_name"],
        players=tuple(PlayerProfile(**player) for player in value["players"]),
        starting_five_ids=tuple(value["starting_five_ids"]),
        three_point_tendency=int(value["three_point_tendency"]),
    )


def _match_seed(fixture_id: str, season_id: str = SEASON_ID) -> int:
    return int.from_bytes(
        hashlib.sha256(f"{fixture_id}:{season_id}".encode()).digest()[:8],
        "big",
    ) & ((1 << 63) - 1)


def _match_inputs(fixture_id: str, home_id: str, away_id: str) -> MatchInputs:
    seed = _match_seed(fixture_id)
    return MatchInputs(
        fixture_id,
        _profile_for_team(home_id),
        _profile_for_team(away_id),
        seed,
    )


def _restore_match_session(
    inputs: MatchInputs,
    snapshot: dict[str, Any],
    engine_version: str,
) -> MatchSession | SpatialMatchSession:
    if engine_version in (
        ENGINE_VERSION,
        PREVIOUS_ENGINE_VERSION,
        LEGACY_ENGINE_VERSION,
    ):
        return SpatialMatchSession(inputs, snapshot)
    if engine_version == BASELINE_ENGINE_VERSION:
        return MatchSession(inputs, snapshot)
    raise ValueError(f"unsupported match engine version: {engine_version}")


def _event_payload(event: MatchEvent) -> dict[str, Any]:
    return {
        "event_id": event.event_id,
        "sequence": event.sequence,
        "event_type": event.event_type.value,
        "period": event.period,
        "game_clock_remaining_seconds": event.game_clock_remaining_seconds,
        "team_id": event.team_id,
        "player_id": event.player_id,
        "points": event.points,
        "details": dict(event.details),
    }


def _insert_events(cursor: Any, match_id: str, events: tuple[MatchEvent, ...]) -> None:
    for event in events:
        payload = _event_payload(event)
        cursor.execute(
            """
            INSERT INTO match_events(
                world_id,match_id,sequence,event_id,event_type,period,
                game_clock_remaining_seconds,team_id,player_id,points,details
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)
            ON CONFLICT (match_id,sequence) DO NOTHING
            RETURNING event_id
            """,
            (
                WORLD_ID,
                match_id,
                event.sequence,
                event.event_id,
                event.event_type.value,
                event.period,
                event.game_clock_remaining_seconds,
                event.team_id,
                event.player_id,
                event.points,
                json.dumps(payload["details"]),
            ),
        )
        if cursor.fetchone() is None:
            cursor.execute(
                "SELECT event_id FROM match_events WHERE match_id=%s AND sequence=%s",
                (match_id, event.sequence),
            )
            existing = cursor.fetchone()
            if existing is None or existing[0] != event.event_id:
                raise RuntimeError(
                    f"Event sequence conflict for match {match_id}, sequence {event.sequence}"
                )


def _upsert_player_box_scores(
    cursor: Any,
    match_id: str,
    lines: tuple[PlayerBoxScore, ...],
) -> None:
    for line in lines:
        cursor.execute(
            """
            INSERT INTO player_box_scores(
                world_id,match_id,player_id,team_id,points,
                field_goals_made,field_goals_attempted,
                three_pointers_made,three_pointers_attempted,
                free_throws_made,free_throws_attempted,rebounds,assists,turnovers,
                minutes_seconds,personal_fouls
            ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (match_id,player_id) DO UPDATE SET
                points=EXCLUDED.points,
                field_goals_made=EXCLUDED.field_goals_made,
                field_goals_attempted=EXCLUDED.field_goals_attempted,
                three_pointers_made=EXCLUDED.three_pointers_made,
                three_pointers_attempted=EXCLUDED.three_pointers_attempted,
                free_throws_made=EXCLUDED.free_throws_made,
                free_throws_attempted=EXCLUDED.free_throws_attempted,
                rebounds=EXCLUDED.rebounds,assists=EXCLUDED.assists,
                turnovers=EXCLUDED.turnovers,
                minutes_seconds=EXCLUDED.minutes_seconds,
                personal_fouls=EXCLUDED.personal_fouls
            """,
            (
                WORLD_ID, match_id, line.player_id, line.team_id, line.points,
                line.field_goals_made, line.field_goals_attempted,
                line.three_pointers_made, line.three_pointers_attempted,
                line.free_throws_made, line.free_throws_attempted,
                line.rebounds, line.assists, line.turnovers, line.minutes_seconds,
                line.personal_fouls,
            ),
        )


def _finalize_competition(
    cursor: Any,
    match_id: str,
    home_points: int,
    away_points: int,
) -> None:
    cursor.execute(
        """
        SELECT fixture_id,world_id FROM matches WHERE id=%s
        """,
        (match_id,),
    )
    fixture_id, world_id = cursor.fetchone()
    cursor.execute(
        """
        SELECT home_team_id,away_team_id,season_id FROM fixtures WHERE id=%s
        """,
        (fixture_id,),
    )
    home_id, away_id, season_id = cursor.fetchone()
    cursor.execute(
        """
        INSERT INTO standings(
            world_id,season_id,team_id,wins,losses,points_for,points_against
        ) VALUES
            (%s,%s,%s,%s,%s,%s,%s),
            (%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (world_id,season_id,team_id) DO UPDATE SET
            wins=standings.wins+EXCLUDED.wins,
            losses=standings.losses+EXCLUDED.losses,
            points_for=standings.points_for+EXCLUDED.points_for,
            points_against=standings.points_against+EXCLUDED.points_against
        """,
        (
            world_id, season_id, home_id,
            int(home_points > away_points),
            int(home_points < away_points),
            home_points, away_points,
            world_id, season_id, away_id,
            int(away_points > home_points),
            int(away_points < home_points),
            away_points, home_points,
        ),
    )


def start_fixture(
    fixture_id: str,
    worker_id: str,
    home_id: str,
    away_id: str,
) -> bool:
    """Start a due match and persist its first bounded possession."""
    inputs = _match_inputs(fixture_id, home_id, away_id)
    session = SpatialMatchSession(inputs)
    progress = session.advance(1)
    input_snapshot = {
        "seed": inputs.seed,
        "home": _team_snapshot(inputs.home),
        "away": _team_snapshot(inputs.away),
        "engine_version": ENGINE_VERSION,
        "ruleset_version": inputs.ruleset_version,
    }
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT 1 FROM fixtures
            WHERE id=%s AND world_id=%s AND status='claimed' AND claimed_by=%s
            FOR UPDATE
            """,
            (fixture_id, WORLD_ID, worker_id),
        )
        if cursor.fetchone() is None:
            return False
        cursor.execute(
            """
            INSERT INTO matches(
                id,world_id,fixture_id,seed,status,event_sequence,
                home_points,away_points,period,snapshot,input_snapshot,
                next_step_at,started_at
            ) VALUES (%s,%s,%s,%s,'running',%s,%s,%s,%s,%s::jsonb,%s::jsonb,
                      now()+(%s * interval '1 second'),now())
            ON CONFLICT (fixture_id) DO NOTHING
            """,
            (
                fixture_id, WORLD_ID, fixture_id, inputs.seed,
                progress.event_sequence, progress.home_points, progress.away_points,
                progress.period, json.dumps(session.snapshot()), json.dumps(input_snapshot),
                _next_step_delay(progress),
            ),
        )
        if cursor.rowcount != 1:
            return False
        _insert_events(cursor, fixture_id, progress.events)
        _upsert_player_box_scores(cursor, fixture_id, progress.player_box_scores)
        cursor.execute(
            """
            UPDATE fixtures SET status='running',claimed_by=NULL,claimed_at=NULL
            WHERE id=%s AND status='claimed' AND claimed_by=%s
            """,
            (fixture_id, worker_id),
        )
        if cursor.rowcount != 1:
            raise RuntimeError(f"Lost fixture lease while starting {fixture_id}")
        if progress.complete:
            _finalize_competition(
                cursor, fixture_id, progress.home_points, progress.away_points
            )
            cursor.execute(
                """
                UPDATE matches SET status='finished',finished_at=now(),result=%s::jsonb
                WHERE id=%s AND status='running'
                """,
                (
                    json.dumps({
                        "home_points": progress.home_points,
                        "away_points": progress.away_points,
                        "periods_played": progress.period,
                    }),
                    fixture_id,
                ),
            )
            cursor.execute(
                "UPDATE fixtures SET status='finished',completed_at=now() WHERE id=%s",
                (fixture_id,),
            )
        if progress.events:
            cursor.execute(
                "SELECT pg_notify('basketball_match_events', %s)",
                (fixture_id,),
            )
    return True


def advance_match(match_id: str, worker_id: str) -> bool:
    """Advance exactly one possession and atomically commit state plus events."""
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT snapshot,input_snapshot,fixture_id
            FROM matches
            WHERE id=%s AND status='running' AND claimed_by=%s
            FOR UPDATE
            """,
            (match_id, worker_id),
        )
        row = cursor.fetchone()
        if row is None:
            return False
        snapshot, inputs_json, fixture_id = row
        home = _team_from_snapshot(inputs_json["home"])
        away = _team_from_snapshot(inputs_json["away"])
        inputs = MatchInputs(
            match_id,
            home,
            away,
            int(inputs_json["seed"]),
            ruleset_version=inputs_json["ruleset_version"],
        )
        engine_version = inputs_json.get("engine_version", BASELINE_ENGINE_VERSION)
        session = _restore_match_session(inputs, snapshot, engine_version)
        progress = session.advance(1)
        _insert_events(cursor, match_id, progress.events)
        _upsert_player_box_scores(cursor, match_id, progress.player_box_scores)
        cursor.execute(
            """
            UPDATE matches SET
                snapshot=%s::jsonb,event_sequence=%s,
                home_points=%s,away_points=%s,period=%s,
                next_step_at=now()+(%s * interval '1 second'),
                claimed_by=NULL,claimed_at=NULL,
                status=%s,
                finished_at=CASE WHEN %s THEN now() ELSE finished_at END,
                updated_at=now()
            WHERE id=%s AND status='running' AND claimed_by=%s
            """,
            (
                json.dumps(session.snapshot()),
                progress.event_sequence,
                progress.home_points,
                progress.away_points,
                progress.period,
                _next_step_delay(progress),
                "finished" if progress.complete else "running",
                progress.complete,
                match_id,
                worker_id,
            ),
        )
        if cursor.rowcount != 1:
            raise RuntimeError(f"Lost match lease while advancing {match_id}")
        if progress.complete:
            cursor.execute(
                """
                UPDATE matches SET result=%s::jsonb
                WHERE id=%s
                """,
                (
                    json.dumps({
                        "home_points": progress.home_points,
                        "away_points": progress.away_points,
                        "periods_played": progress.period,
                    }),
                    match_id,
                ),
            )
            _finalize_competition(
                cursor, match_id, progress.home_points, progress.away_points
            )
            cursor.execute(
                """
                UPDATE fixtures SET status='finished',completed_at=now()
                WHERE id=%s AND status='running'
                """,
                (fixture_id,),
            )
        if progress.events:
            cursor.execute(
                "SELECT pg_notify('basketball_match_events', %s)",
                (match_id,),
            )
    return True


def coordinator_loop() -> None:
    install_signal_handlers()
    initialize_world()
    with psycopg.connect(database_url(), autocommit=True) as leader_connection:
        with leader_connection.cursor() as cursor:
            cursor.execute(
                "SELECT pg_try_advisory_lock(hashtextextended(%s,0))",
                (WORLD_ID,),
            )
            lock_result = cursor.fetchone()
            if lock_result is None:
                raise RuntimeError("Could not read the coordinator lock result")
            if not lock_result[0]:
                raise RuntimeError(f"Another coordinator owns world {WORLD_ID}")
        heartbeat("coordinator", "running", "world scheduler started")
        try:
            while _running:
                with connect() as connection, connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE worlds SET world_time=now(),updated_at=now() WHERE id=%s",
                        (WORLD_ID,),
                    )
                    cursor.execute(
                        """
                        UPDATE matches SET claimed_by=NULL,claimed_at=NULL
                        WHERE world_id=%s AND status='running'
                          AND claimed_at < now() - (%s * interval '1 second')
                        """,
                        (WORLD_ID, LEASE_SECONDS),
                    )
                    cursor.execute(
                        """
                        UPDATE fixtures SET status='scheduled',claimed_by=NULL,claimed_at=NULL
                        WHERE world_id=%s AND status='claimed'
                          AND claimed_at < now() - (%s * interval '1 second')
                        """,
                        (WORLD_ID, LEASE_SECONDS),
                    )
                advance_competition_round()
                heartbeat("coordinator", "running", "world clock advanced")
                time.sleep(1)
        finally:
            with leader_connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_unlock(hashtextextended(%s,0))",
                    (WORLD_ID,),
                )
            heartbeat("coordinator", "stopped", "graceful shutdown")


def worker_loop() -> None:
    install_signal_handlers()
    initialize_world()
    heartbeat("match-worker", "running", "worker started")
    last_heartbeat = time.monotonic()
    try:
        while _running:
            now = time.monotonic()
            if now - last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
                heartbeat("match-worker", "running", "worker polling")
                last_heartbeat = now
            fixtures = claim_active_round_fixtures(PROCESS_ID, limit=1)
            if fixtures:
                fixture_id, home_id, away_id = fixtures[0]
                start_fixture(fixture_id, PROCESS_ID, home_id, away_id)
                heartbeat("match-worker", "running", f"started {fixture_id}")
                continue
            matches = claim_due_matches(PROCESS_ID, limit=1)
            if matches:
                match_id = matches[0]
                advance_match(match_id, PROCESS_ID)
                heartbeat("match-worker", "running", f"advanced {match_id}")
                continue
            time.sleep(POLL_SECONDS)
    except Exception as error:
        heartbeat("match-worker", "degraded", str(error))
        raise
    finally:
        heartbeat("match-worker", "stopped", "graceful shutdown")


def main_coordinator() -> None:
    coordinator_loop()


def main_worker() -> None:
    worker_loop()


def initialize_command() -> None:
    initialize_world()
    print(f"Initialized world {WORLD_ID}, season {SEASON_ID}")
