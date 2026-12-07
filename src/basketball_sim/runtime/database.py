"""PostgreSQL schema and connection helpers."""

from __future__ import annotations

import os
from contextlib import contextmanager
from collections.abc import Iterator

import psycopg


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS worlds (
    id text PRIMARY KEY,
    status text NOT NULL CHECK (status IN ('initializing','running','paused','stopped')),
    world_time timestamptz NOT NULL,
    engine_version text NOT NULL,
    ruleset_version text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS teams (
    id text PRIMARY KEY,
    world_id text NOT NULL REFERENCES worlds(id),
    display_name text NOT NULL,
    conference text NOT NULL,
    division text NOT NULL,
    venue_timezone text NOT NULL
);

CREATE TABLE IF NOT EXISTS players (
    id text PRIMARY KEY,
    display_name text NOT NULL,
    profile jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS rosters (
    world_id text NOT NULL REFERENCES worlds(id),
    season_id text NOT NULL,
    team_id text NOT NULL REFERENCES teams(id),
    player_id text NOT NULL REFERENCES players(id),
    roster_order integer NOT NULL,
    starter boolean NOT NULL DEFAULT false,
    PRIMARY KEY (world_id, season_id, team_id, player_id),
    UNIQUE (world_id, season_id, team_id, roster_order)
);

CREATE TABLE IF NOT EXISTS fixtures (
    id text PRIMARY KEY,
    world_id text NOT NULL REFERENCES worlds(id),
    season_id text NOT NULL,
    stage text NOT NULL DEFAULT 'regular_season',
    home_team_id text NOT NULL,
    away_team_id text NOT NULL,
    tipoff_utc timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN ('scheduled','claimed','running','finished','cancelled')),
    claimed_by text,
    claimed_at timestamptz,
    completed_at timestamptz,
    UNIQUE (world_id, season_id, home_team_id, away_team_id, tipoff_utc)
);
CREATE INDEX IF NOT EXISTS fixtures_due_idx ON fixtures(status, tipoff_utc);

CREATE TABLE IF NOT EXISTS matches (
    id text PRIMARY KEY,
    world_id text NOT NULL REFERENCES worlds(id),
    fixture_id text NOT NULL UNIQUE REFERENCES fixtures(id),
    seed bigint NOT NULL,
    status text NOT NULL DEFAULT 'preparing'
        CHECK (status IN ('preparing','running','finished','failed')),
    event_sequence bigint NOT NULL DEFAULT 0,
    home_points integer NOT NULL DEFAULT 0,
    away_points integer NOT NULL DEFAULT 0,
    period integer NOT NULL DEFAULT 0,
    snapshot jsonb,
    input_snapshot jsonb NOT NULL,
    next_step_at timestamptz NOT NULL DEFAULT now(),
    claimed_by text,
    claimed_at timestamptz,
    result jsonb,
    started_at timestamptz,
    finished_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS match_events (
    world_id text NOT NULL,
    match_id text NOT NULL REFERENCES matches(id),
    sequence bigint NOT NULL,
    event_id text NOT NULL UNIQUE,
    event_type text NOT NULL,
    period integer NOT NULL,
    game_clock_remaining_seconds integer NOT NULL,
    team_id text,
    player_id text,
    points integer NOT NULL DEFAULT 0,
    details jsonb NOT NULL DEFAULT '{}'::jsonb,
    committed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (match_id, sequence)
);
CREATE INDEX IF NOT EXISTS match_events_sequence_idx
    ON match_events(match_id, sequence);

CREATE TABLE IF NOT EXISTS player_box_scores (
    world_id text NOT NULL,
    match_id text NOT NULL REFERENCES matches(id),
    player_id text NOT NULL,
    team_id text NOT NULL,
    points integer NOT NULL DEFAULT 0,
    field_goals_made integer NOT NULL DEFAULT 0,
    field_goals_attempted integer NOT NULL DEFAULT 0,
    three_pointers_made integer NOT NULL DEFAULT 0,
    three_pointers_attempted integer NOT NULL DEFAULT 0,
    free_throws_made integer NOT NULL DEFAULT 0,
    free_throws_attempted integer NOT NULL DEFAULT 0,
    rebounds integer NOT NULL DEFAULT 0,
    assists integer NOT NULL DEFAULT 0,
    turnovers integer NOT NULL DEFAULT 0,
    minutes_seconds integer NOT NULL DEFAULT 0,
    personal_fouls integer NOT NULL DEFAULT 0,
    PRIMARY KEY (match_id, player_id)
);
ALTER TABLE player_box_scores
    ADD COLUMN IF NOT EXISTS minutes_seconds integer NOT NULL DEFAULT 0;
ALTER TABLE player_box_scores
    ADD COLUMN IF NOT EXISTS personal_fouls integer NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS standings (
    world_id text NOT NULL REFERENCES worlds(id),
    season_id text NOT NULL,
    team_id text NOT NULL,
    wins integer NOT NULL DEFAULT 0,
    losses integer NOT NULL DEFAULT 0,
    points_for integer NOT NULL DEFAULT 0,
    points_against integer NOT NULL DEFAULT 0,
    PRIMARY KEY (world_id, season_id, team_id)
);

CREATE TABLE IF NOT EXISTS runtime_heartbeat (
    process_id text PRIMARY KEY,
    world_id text NOT NULL,
    role text NOT NULL,
    status text NOT NULL,
    detail text,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);
"""


def database_url() -> str:
    value = os.environ.get("BASKETBALL_SIM_DATABASE_URL")
    if not value:
        raise RuntimeError(
            "Set BASKETBALL_SIM_DATABASE_URL to the PostgreSQL DSN for the world database"
        )
    return value


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    with psycopg.connect(database_url(), autocommit=False) as connection:
        yield connection


def migrate() -> None:
    with connect() as connection:
        with connection.cursor() as cursor:
            for statement in SCHEMA_SQL.split(";"):
                if statement.strip():
                    cursor.execute(statement)
            cursor.execute(
                """
                INSERT INTO schema_migrations(version)
                VALUES (3)
                ON CONFLICT (version) DO NOTHING
                """
            )
