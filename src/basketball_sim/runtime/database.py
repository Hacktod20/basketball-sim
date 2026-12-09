"""PostgreSQL schema and connection helpers."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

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
ALTER TABLE rosters
    ADD COLUMN IF NOT EXISTS two_way boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS availability_status text NOT NULL DEFAULT 'Available';

CREATE TABLE IF NOT EXISTS fixtures (
    id text PRIMARY KEY,
    world_id text NOT NULL REFERENCES worlds(id),
    season_id text NOT NULL,
    stage text NOT NULL DEFAULT 'regular_season',
    home_team_id text NOT NULL,
    away_team_id text NOT NULL,
    round_number integer,
    tipoff_utc timestamptz NOT NULL,
    status text NOT NULL CHECK (status IN ('scheduled','claimed','running','finished','cancelled')),
    claimed_by text,
    claimed_at timestamptz,
    completed_at timestamptz,
    UNIQUE (world_id, season_id, home_team_id, away_team_id, tipoff_utc)
);
ALTER TABLE fixtures ADD COLUMN IF NOT EXISTS round_number integer;
CREATE INDEX IF NOT EXISTS fixtures_round_idx
    ON fixtures(world_id,season_id,round_number,status);

CREATE TABLE IF NOT EXISTS competition_rounds (
    world_id text NOT NULL REFERENCES worlds(id),
    season_id text NOT NULL,
    round_number integer NOT NULL CHECK (round_number > 0),
    status text NOT NULL CHECK (
        status IN ('queued','active','intermission','completed')
    ),
    activated_at timestamptz,
    completed_at timestamptz,
    break_ends_at timestamptz,
    PRIMARY KEY (world_id,season_id,round_number)
);
CREATE INDEX IF NOT EXISTS competition_rounds_progress_idx
    ON competition_rounds(world_id,season_id,status,round_number);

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
CREATE INDEX IF NOT EXISTS match_events_world_idx
    ON match_events(world_id, match_id, sequence);

CREATE TABLE IF NOT EXISTS world_activity (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    world_id text NOT NULL REFERENCES worlds(id),
    activity_type text NOT NULL,
    match_id text,
    match_event_id text,
    match_sequence bigint,
    occurred_at timestamptz NOT NULL,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE UNIQUE INDEX IF NOT EXISTS world_activity_match_event_idx
    ON world_activity(world_id, match_event_id)
    WHERE match_event_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS world_activity_cursor_idx
    ON world_activity(world_id, id);

CREATE TABLE IF NOT EXISTS api_match_event_cursors (
    world_id text NOT NULL REFERENCES worlds(id),
    match_id text NOT NULL REFERENCES matches(id),
    last_sequence bigint NOT NULL DEFAULT 0,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (world_id, match_id)
);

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
CREATE INDEX IF NOT EXISTS player_box_scores_player_match_idx
    ON player_box_scores(player_id, match_id);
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

ALTER TABLE teams
    ADD COLUMN IF NOT EXISTS nba_team_id text,
    ADD COLUMN IF NOT EXISTS abbreviation text,
    ADD COLUMN IF NOT EXISTS logo_path text;

CREATE TABLE IF NOT EXISTS nba_players (
    player_id text PRIMARY KEY,
    display_name text NOT NULL,
    first_season integer,
    last_season integer,
    birth_date date,
    country text,
    college text,
    height_inches integer,
    weight_pounds integer,
    position text,
    jersey_number text,
    two_way boolean,
    source jsonb NOT NULL DEFAULT '{}'::jsonb,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS nba_team_memberships (
    player_id text NOT NULL REFERENCES nba_players(player_id),
    team_id text NOT NULL,
    season integer NOT NULL,
    season_type text NOT NULL DEFAULT 'regular_season',
    PRIMARY KEY (player_id, team_id, season, season_type)
);

CREATE TABLE IF NOT EXISTS nba_team_seasons (
    season integer NOT NULL,
    team_id text NOT NULL,
    nba_abbreviation text,
    full_name text,
    is_nba boolean NOT NULL,
    conference text,
    division text,
    cup_group text,
    PRIMARY KEY (season, team_id)
);

CREATE TABLE IF NOT EXISTS nba_player_seasons (
    player_id text NOT NULL REFERENCES nba_players(player_id),
    season integer NOT NULL,
    season_type text NOT NULL,
    team_id text,
    age double precision,
    gp integer,
    min double precision,
    stats jsonb NOT NULL,
    source text NOT NULL,
    source_updated_at timestamptz,
    PRIMARY KEY (player_id, season, season_type)
);

CREATE TABLE IF NOT EXISTS nba_rosters_daily (
    season integer NOT NULL,
    as_of_date date NOT NULL,
    team_id text NOT NULL,
    player_id text NOT NULL REFERENCES nba_players(player_id),
    jersey_number text,
    position text,
    two_way boolean NOT NULL DEFAULT false,
    how_acquired text,
    PRIMARY KEY (season, as_of_date, team_id, player_id)
);

CREATE TABLE IF NOT EXISTS nba_player_game_logs (
    season integer NOT NULL,
    game_id text NOT NULL,
    player_id text NOT NULL REFERENCES nba_players(player_id),
    team_id text,
    opponent_team_id text,
    game_date date,
    stats jsonb NOT NULL,
    source text NOT NULL,
    PRIMARY KEY (season, game_id, player_id)
);

CREATE TABLE IF NOT EXISTS nba_games (
    season integer NOT NULL,
    game_id text PRIMARY KEY,
    game_date date,
    status text,
    label text,
    sub_label text,
    home_team_id text,
    away_team_id text,
    source jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS nba_game_events (
    season integer NOT NULL,
    game_id text NOT NULL,
    action_id integer NOT NULL,
    action_number integer,
    period integer,
    time double precision,
    team_id text,
    player_id text,
    action_type text,
    sub_type text,
    description text,
    shot_result text,
    is_field_goal boolean,
    shot_value integer,
    shot_distance integer,
    x integer,
    y integer,
    points integer,
    home_score integer,
    away_score integer,
    source text NOT NULL,
    PRIMARY KEY (season, game_id, action_id)
);

CREATE TABLE IF NOT EXISTS nba_game_rotations (
    season integer NOT NULL,
    game_id text NOT NULL,
    team_id text,
    player_id text NOT NULL,
    period integer,
    in_time double precision,
    out_time double precision,
    points integer,
    plus_minus integer,
    source text NOT NULL,
    PRIMARY KEY (season, game_id, player_id, period, in_time)
);

CREATE TABLE IF NOT EXISTS nba_player_availability (
    season integer NOT NULL,
    game_id text,
    team_id text,
    player_id text NOT NULL REFERENCES nba_players(player_id),
    report_time timestamptz,
    status text,
    reason text,
    detail text,
    played boolean,
    source text NOT NULL
);
ALTER TABLE nba_player_availability
    DROP CONSTRAINT IF EXISTS nba_player_availability_pkey;
CREATE UNIQUE INDEX IF NOT EXISTS nba_player_availability_identity_idx
    ON nba_player_availability(
        season, coalesce(game_id,''), player_id,
        coalesce(report_time,'epoch'::timestamptz), source
    );

CREATE TABLE IF NOT EXISTS nba_combine_measurements (
    player_id text NOT NULL,
    display_name text NOT NULL,
    combine_year integer,
    position text,
    height_wo_shoes double precision,
    height_w_shoes double precision,
    wingspan double precision,
    standing_reach double precision,
    weight_pounds double precision,
    source_name text NOT NULL,
    source_url text NOT NULL,
    source_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (player_id, combine_year)
);
ALTER TABLE nba_combine_measurements
    DROP CONSTRAINT IF EXISTS nba_combine_measurements_pkey;
CREATE UNIQUE INDEX IF NOT EXISTS nba_combine_measurements_player_year_idx
    ON nba_combine_measurements(player_id, combine_year);

CREATE TABLE IF NOT EXISTS nba_player_profiles (
    player_id text PRIMARY KEY REFERENCES nba_players(player_id),
    profile jsonb NOT NULL,
    source jsonb NOT NULL,
    model_version text NOT NULL,
    confidence double precision NOT NULL,
    sample_size integer NOT NULL,
    calculated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS nba_sync_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source text NOT NULL,
    status text NOT NULL CHECK (status IN ('running','completed','failed')),
    checkpoint jsonb NOT NULL DEFAULT '{}'::jsonb,
    counts jsonb NOT NULL DEFAULT '{}'::jsonb,
    error text,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz
);

CREATE TABLE IF NOT EXISTS nba_asset_manifest (
    team_id text PRIMARY KEY,
    abbreviation text NOT NULL UNIQUE,
    display_name text NOT NULL,
    asset_path text NOT NULL,
    source_url text,
    source_repository text,
    source_filename text,
    sha256 text,
    rights_status text,
    updated_at timestamptz NOT NULL DEFAULT now()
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
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                ("basketball-sim:schema-migration",),
            )
            for statement in SCHEMA_SQL.split(";"):
                if statement.strip():
                    cursor.execute(statement)
            cursor.execute(
                """
                INSERT INTO schema_migrations(version)
                VALUES (3),(4),(5)
                ON CONFLICT (version) DO NOTHING
                """
            )
