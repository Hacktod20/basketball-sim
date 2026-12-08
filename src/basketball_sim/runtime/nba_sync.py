"""Offline NBA source synchronization and real-player profile publication."""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import unicodedata
import urllib.request
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import psycopg

from basketball_sim.runtime.database import connect, migrate

CATALOG_URL = "https://basketball-data.billmill.org/nba/nba.duckdb"
BOX_SCORE_URL = "https://boxscorelab.com/downloads/2026-27-player-season-totals.csv"
COMBINE_URL = (
    "https://raw.githubusercontent.com/ismayc/nba-season-data/main/"
    "data/combine/anthro.csv"
)
SOURCE_UPDATED = "2026-12-08"
PROFILE_VERSION = "nba-derived-profile-1.1.0"
SEASON = 2027
NEUTRAL_PROFILE = {
    "rim_shooting": 50,
    "midrange_shooting": 50,
    "three_point_shooting": 50,
    "free_throw_shooting": 50,
    "ball_handling": 50,
    "passing": 50,
    "offensive_rebounding": 50,
    "defensive_rebounding": 50,
    "defense": 50,
    "usage": 50,
    "stamina": 50,
    "decision_making": 50,
    "offensive_awareness": 50,
    "defensive_awareness": 50,
    "perimeter_defense": 50,
    "interior_defense": 50,
    "steal": 50,
    "shot_block": 50,
    "strength": 50,
    "speed": 50,
    "acceleration": 50,
    "height_inches": None,
    "weight_pounds": None,
    "wingspan_inches": None,
}

TEAM_IDS = {
    "ATL": "1610612737",
    "BOS": "1610612738",
    "BKN": "1610612751",
    "CHA": "1610612766",
    "CHI": "1610612741",
    "CLE": "1610612739",
    "DAL": "1610612742",
    "DEN": "1610612743",
    "DET": "1610612765",
    "GSW": "1610612744",
    "HOU": "1610612745",
    "IND": "1610612754",
    "LAC": "1610612746",
    "LAL": "1610612747",
    "MEM": "1610612763",
    "MIA": "1610612748",
    "MIL": "1610612749",
    "MIN": "1610612750",
    "NOP": "1610612740",
    "NYK": "1610612752",
    "OKC": "1610612760",
    "ORL": "1610612753",
    "PHI": "1610612755",
    "PHX": "1610612756",
    "POR": "1610612757",
    "SAC": "1610612758",
    "SAS": "1610612759",
    "TOR": "1610612761",
    "UTA": "1610612762",
    "WAS": "1610612764",
}


def _clamp(value: float) -> int:
    return max(0, min(100, round(value)))


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _normalize_name(value: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return " ".join(ascii_name.casefold().replace(".", "").replace("'", "").split())


def _resolve_player_id(
    source_id: str | None,
    name: str,
    known_ids: set[str],
    ids_by_name: dict[str, list[str]],
) -> str | None:
    if source_id is not None and source_id in known_ids:
        return source_id
    matches = ids_by_name.get(_normalize_name(name), [])
    return matches[0] if len(matches) == 1 else None


def _download_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Basketball-Sim/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = response.read()
    if not isinstance(payload, bytes):
        raise RuntimeError("Unexpected non-byte response payload")
    return payload.decode("utf-8")


def _download_csv_optional(url: str) -> tuple[list[dict[str, str]], str | None]:
    try:
        content = _download_text(url)
        return list(csv.DictReader(io.StringIO(content))), None
    except (OSError, TimeoutError, UnicodeError, csv.Error) as error:
        return [], f"{type(error).__name__}: {error}"


def _duck_rows(
    connection: duckdb.DuckDBPyConnection,
    sql: str,
) -> list[dict[str, Any]]:
    cursor = connection.execute(sql)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _duck_batches(
    connection: duckdb.DuckDBPyConnection,
    sql: str,
    batch_size: int = 5000,
) -> Iterator[list[dict[str, Any]]]:
    cursor = connection.execute(sql)
    names = [column[0] for column in cursor.description]
    while rows := cursor.fetchmany(batch_size):
        yield [dict(zip(names, row, strict=True)) for row in rows]


def _duck_seasons(connection: duckdb.DuckDBPyConnection, table: str) -> list[int]:
    return [
        int(row[0])
        for row in connection.execute(
            f"SELECT DISTINCT season FROM nba.{table} ORDER BY season"
        ).fetchall()
    ]


def _sync_run(cursor: psycopg.Cursor[Any], source: str) -> int:
    cursor.execute(
        """
        INSERT INTO nba_sync_runs(source,status)
        VALUES (%s,'running') RETURNING id
        """,
        (source,),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Could not create synchronization run")
    return int(row[0])


def _write_player_profile(cursor: psycopg.Cursor[Any], row: tuple[Any, ...]) -> None:
    (
        player_id,
        source_season,
        raw_stats,
        gp,
        minutes,
        height_wo,
        height_w,
        wingspan,
        reach,
        weight,
        position,
    ) = row
    stats = raw_stats if isinstance(raw_stats, dict) else json.loads(raw_stats)
    box = stats.get("boxscorelab") or {}
    ts = _number(stats.get("ts_pct"))
    fg2 = _number(stats.get("fg2_pct"))
    fg3 = _number(stats.get("fg3_pct"))
    ft = _number(stats.get("ft_pct"))
    usg = _number(stats.get("usg_pct"))
    ast_pct = _number(stats.get("ast_pct"))
    ast_to = _number(stats.get("ast_to"))
    tov_pct = _number(stats.get("tm_tov_pct"))
    reb_pct = _number(stats.get("reb_pct"))
    dreb_pct = _number(stats.get("dreb_pct"))
    pct_stl = _number(stats.get("pct_stl"))
    pct_blk = _number(stats.get("pct_blk"))
    def_rating = _number(stats.get("def_rating"))

    if box:
        ts = _number(box.get("ts_pct")) if box.get("ts_pct") is not None else ts
        fg2 = _number(box.get("two_point_pct")) or fg2
        fg3 = _number(box.get("three_point_pct")) or fg3
        ft = _number(box.get("free_throw_pct")) or ft
        usg = _number(box.get("usage_rate")) or usg
        ast_pct = _number(box.get("ast_pct")) or ast_pct
        tov_pct = _number(box.get("tov_pct")) or tov_pct
        reb_pct = _number(box.get("reb_pct")) or reb_pct

    finishing = _clamp(
        ((_number(stats.get("fg2_pct")) or 0) * 100) * 0.55
        + ((_number(stats.get("ts_pct")) or 0) * 100) * 0.45
    )
    rim = finishing
    mid = _clamp((fg2 or 0.50) * 100)
    three = _clamp((fg3 or 0.35) * 100)
    free_throw = _clamp((ft or 0.75) * 100)
    ball_handling = _clamp(
        50 + ((usg or 0.20) - 0.20) * 180 + ((ast_pct or 0.15) - 0.15) * 120
    )
    passing = _clamp(
        50 + ((ast_pct or 0.15) - 0.15) * 220
        - ((tov_pct or 0.12) - 0.12) * 90
    )
    offensive_rebound = _clamp(
        50 + ((stats.get("oreb_pct") or 0) * 100 - 7) * 4
    )
    defensive_rebound = _clamp(
        50 + ((dreb_pct or reb_pct or 0.12) * 100 - 12) * 3
    )
    steals = _clamp(50 + ((pct_stl or 0.015) * 100 - 1.5) * 15)
    blocks = _clamp(50 + ((pct_blk or 0.015) * 100 - 1.5) * 15)
    interior = _clamp(
        50 + blocks * 0.25 + defensive_rebound * 0.25
        - ((def_rating or 112) - 112) * 1.1
    )
    perimeter = _clamp(
        50 + steals * 0.25 + ((def_rating or 112) - 112) * -0.9
    )
    defense = _clamp((interior + perimeter) / 2)

    sample = int(gp or 0)
    measured_weight = _number(weight)
    measured_reach = _number(reach)
    strength = (
        _clamp(50 + (measured_weight - 210) * 0.35)
        if measured_weight is not None else 50
    )
    speed = (
        _clamp(72 + (measured_reach - 102) * 0.15
               - (measured_weight - 210) * 0.08)
        if measured_reach is not None and measured_weight is not None else 50
    )
    acceleration = (
        _clamp(72 - (measured_weight - 210) * 0.05)
        if measured_weight is not None else 50
    )
    stamina = _clamp(
        55 + min(35, sample * 0.45)
        + min(10, ((_number(minutes) or 0) / max(1, sample)) / 38 * 10)
    )
    profile = {
        "rim_shooting": rim,
        "midrange_shooting": mid,
        "three_point_shooting": three,
        "free_throw_shooting": free_throw,
        "ball_handling": ball_handling,
        "passing": passing,
        "offensive_rebounding": offensive_rebound,
        "defensive_rebounding": defensive_rebound,
        "defense": defense,
        "usage": _clamp((usg or 0.20) * 100),
        "stamina": stamina,
        "decision_making": _clamp(
            50 + ((ast_to or 1.5) - 1.5) * 12
            - ((tov_pct or 0.12) - 0.12) * 100
        ),
        "offensive_awareness": _clamp(50 + ((ts or 0.55) - 0.55) * 120),
        "defensive_awareness": defense,
        "perimeter_defense": perimeter,
        "interior_defense": interior,
        "steal": steals,
        "shot_block": blocks,
        "strength": strength,
        "speed": speed,
        "acceleration": acceleration,
        "height_inches": _number(height_w or height_wo),
        "weight_pounds": measured_weight,
        "wingspan_inches": _number(wingspan),
        "position": position,
    }
    sample_confidence = _clamp(min(95, 35 + sample * 2.0)) if sample else 0
    rating_fields = (
        "rim_shooting", "midrange_shooting", "three_point_shooting",
        "free_throw_shooting", "ball_handling", "passing",
        "offensive_rebounding", "defensive_rebounding", "defense",
        "usage", "stamina", "decision_making", "offensive_awareness",
        "defensive_awareness", "perimeter_defense", "interior_defense",
        "steal", "shot_block",
    )
    rating_confidence = {
        field: sample_confidence / 100 for field in rating_fields
    }
    physical_confidence = {
        field: (
            1.0
            if profile[field] is not None
            and field in ("height_inches", "weight_pounds", "wingspan_inches")
            else sample_confidence / 200
            if (
                field in ("strength", "acceleration") and measured_weight is not None
            ) or (
                field == "speed"
                and measured_weight is not None
                and measured_reach is not None
            )
            else 0.0
        )
        for field in (
            "height_inches", "weight_pounds", "wingspan_inches",
            "strength", "speed", "acceleration",
        )
    }
    source_statistics = {
        field: stats.get(field)
        for field in (
            "poss", "pts", "fg2_pct", "fg3_pct", "ft_pct",
            "usg_pct", "ast_pct", "ast_to", "tm_tov_pct",
            "oreb_pct", "dreb_pct", "reb_pct", "pct_stl",
            "pct_blk", "def_rating", "ts_pct",
        )
    }
    if box:
        source_statistics["boxscorelab"] = box
    cursor.execute(
        """
        INSERT INTO nba_player_profiles(
            player_id,profile,source,model_version,confidence,
            sample_size,calculated_at
        ) VALUES (%s,%s::jsonb,%s::jsonb,%s,%s,%s,now())
        ON CONFLICT(player_id) DO UPDATE SET
            profile=EXCLUDED.profile,source=EXCLUDED.source,
            model_version=EXCLUDED.model_version,
            confidence=EXCLUDED.confidence,
            sample_size=EXCLUDED.sample_size,calculated_at=now()
        """,
        (
            player_id,
            json.dumps(profile),
            json.dumps({
                "nba_player_seasons": str(source_season),
                "combine": bool(wingspan or weight or height_wo),
                "boxscorelab": bool(box),
                "formula_version": PROFILE_VERSION,
                "source_statistics": source_statistics,
                "rating_confidence": rating_confidence,
                "physical_estimate_confidence": physical_confidence,
                "sample_size_games": sample,
                "calculated_at": datetime.now(UTC).isoformat(),
                "estimates": {
                    "rim_shooting": "proxied from two-point and true-shooting percentage",
                    "midrange_shooting": "proxied from overall two-point percentage",
                    "speed": (
                        "estimated from combine standing reach and weight"
                        if measured_weight is not None and measured_reach is not None
                        else "neutral due to missing validated speed measurements"
                    ),
                    "acceleration": (
                        "estimated from combine weight"
                        if measured_weight is not None
                        else (
                            "neutral due to missing validated acceleration "
                            "measurements"
                        )
                    ),
                    "strength": (
                        "estimated from combine weight"
                        if measured_weight is not None
                        else "neutral due to missing weight measurements"
                    ),
                },
            }),
            PROFILE_VERSION,
            sample_confidence / 100,
            sample,
        ),
    )


def rederive_persisted_profiles(world_id: str, season_id: str) -> dict[str, int]:
    """Rebuild profiles from already imported seasons without contacting sources."""
    migrate()
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT DISTINCT ON (ps.player_id)
                   ps.player_id,ps.season,ps.stats,ps.gp,ps.min,
                   c.height_wo_shoes,c.height_w_shoes,c.wingspan,
                   c.standing_reach,c.weight_pounds,c.position
            FROM nba_player_seasons ps
            LEFT JOIN LATERAL (
                SELECT height_wo_shoes,height_w_shoes,wingspan,
                       standing_reach,weight_pounds,position
                FROM nba_combine_measurements cm
                WHERE cm.player_id=ps.player_id
                ORDER BY cm.combine_year DESC LIMIT 1
            ) c ON TRUE
            WHERE ps.season_type='regular_season'
            ORDER BY ps.player_id,ps.season DESC
            """
        )
        player_seasons = cursor.fetchall()
        for row in player_seasons:
            _write_player_profile(cursor, row)

        cursor.execute(
            """
            SELECT p.id,p.display_name,p.profile,r.two_way,r.availability_status,
                   n.profile
            FROM players p
            JOIN rosters r ON r.player_id=p.id
            LEFT JOIN nba_player_profiles n ON n.player_id=p.id
            WHERE r.world_id=%s AND r.season_id=%s
            """,
            (world_id, season_id),
        )
        runtime_players = cursor.fetchall()
        for player_id, name, old_profile, two_way, availability, raw_profile in runtime_players:
            if raw_profile is None:
                continue
            profile = raw_profile if isinstance(raw_profile, dict) else json.loads(raw_profile)
            existing = old_profile if isinstance(old_profile, dict) else json.loads(old_profile)
            profile.update({
                "id": str(player_id),
                "name": str(name),
                "available": str(availability).casefold() not in {
                    "out", "inactive", "suspended",
                },
                "two_way": bool(two_way),
                "position": profile.get("position") or existing.get("position"),
            })
            cursor.execute(
                "UPDATE players SET profile=%s::jsonb WHERE id=%s",
                (json.dumps(profile), player_id),
            )

        cursor.execute(
            """
            SELECT DISTINCT team_id FROM rosters
            WHERE world_id=%s AND season_id=%s ORDER BY team_id
            """,
            (world_id, season_id),
        )
        team_ids = [str(row[0]) for row in cursor.fetchall()]
        for team_id in team_ids:
            cursor.execute(
                """
                SELECT r.player_id,
                       coalesce((p.profile->>$$usage$$)::integer,50),
                       r.availability_status
                FROM rosters r JOIN players p ON p.id=r.player_id
                WHERE r.world_id=%s AND r.season_id=%s AND r.team_id=%s
                ORDER BY r.roster_order
                """,
                (world_id, season_id, team_id),
            )
            roster = cursor.fetchall()
            eligible = [
                row for row in roster
                if str(row[2]).casefold() not in {"out", "inactive", "suspended"}
            ]
            eligible.sort(key=lambda row: int(row[1]), reverse=True)
            starters = {str(row[0]) for row in eligible[:5]}
            if len(starters) < 5:
                starters.update(str(row[0]) for row in roster if str(row[0]) not in starters)
            cursor.execute(
                """
                UPDATE rosters SET starter=(player_id=ANY(%s))
                WHERE world_id=%s AND season_id=%s AND team_id=%s
                """,
                (list(starters), world_id, season_id, team_id),
            )

        cursor.execute(
            """
            SELECT
                (SELECT count(*) FROM nba_player_profiles),
                (SELECT count(*) FROM rosters r
                 JOIN nba_player_profiles p ON p.player_id=r.player_id
                 WHERE r.world_id=%s AND r.season_id=%s),
                (SELECT count(*) FROM rosters r
                 JOIN nba_player_profiles p ON p.player_id=r.player_id
                 WHERE r.world_id=%s AND r.season_id=%s AND p.sample_size>0)
            """,
            (world_id, season_id, world_id, season_id),
        )
        coverage = cursor.fetchone()
        if coverage is None:
            raise RuntimeError("Could not verify rederived profile coverage")
    return {
        "derived_profiles": int(coverage[0]),
        "current_roster_profiles": int(coverage[1]),
        "current_roster_profiles_with_observed_stats": int(coverage[2]),
        "current_roster_profiles_without_observed_stats": (
            int(coverage[1]) - int(coverage[2])
        ),
    }


def synchronize_nba_data(world_id: str, season_id: str) -> dict[str, Any]:
    migrate()
    counts: dict[str, Any] = {}
    postgres_context = connect()
    postgres = postgres_context.__enter__()
    try:
        with postgres.cursor() as cursor:
            run_id = _sync_run(cursor, "llimllib-nba-duckdb")
        postgres.commit()
    except Exception:
        postgres_context.__exit__(None, None, None)
        raise

    duck: duckdb.DuckDBPyConnection | None = None
    try:
        duck_home = Path(os.environ.get(
            "BASKETBALL_SIM_DUCKDB_HOME",
            "/tmp/basketball-sim-duckdb",
        ))
        duck_home.mkdir(parents=True, exist_ok=True)
        duck = duckdb.connect(config={"home_directory": str(duck_home)})
        duck.execute("INSTALL httpfs")
        duck.execute("LOAD httpfs")
        duck.execute(f"ATTACH '{CATALOG_URL}' AS nba (READ_ONLY)")

        players = _duck_rows(
            duck,
            "SELECT player_id,name,first_season,last_season FROM nba.players",
        )
        player_seasons = _duck_rows(
            duck,
            """
            SELECT season,season_type,player_id,team_id,age,gp,min,poss,
                   pts,reb,ast,stl,blk,tov,fgm,fga,fg_pct,fg2m,fg2a,fg2_pct,
                   fg3m,fg3a,fg3_pct,ftm,fta,ft_pct,oreb_pct,dreb_pct,reb_pct,
                   ast_pct,ast_to,tm_tov_pct,usg_pct,ts_pct,efg_pct,
                   def_rating,off_rating,pct_stl,pct_blk,player_height,
                   player_height_inches,player_weight,country,draft_year,
                   draft_round,draft_number,college
            FROM nba.player_season_stats
            """,
        )
        team_seasons = _duck_rows(
            duck,
            f"""
            SELECT season,team_id,nba_abbrev,is_nba
            FROM nba.team_seasons
            WHERE season={SEASON} AND is_nba=true
            """,
        )
        current_abbreviations = {
            str(row["nba_abbrev"]).upper() for row in team_seasons
        }
        missing_teams = set(TEAM_IDS) - current_abbreviations
        if missing_teams:
            raise RuntimeError(
                f"NBA catalog is missing 2026-27 teams: {', '.join(sorted(missing_teams))}"
            )
        all_team_seasons = _duck_rows(
            duck,
            """
            SELECT season,team_id,nba_abbrev,full_name,is_nba,conference,division,cup_group
            FROM nba.team_seasons WHERE is_nba=true
            """,
        )
        rosters = _duck_rows(
            duck,
            f"""
            SELECT season,as_of_date,team_id,player_id,num,position,two_way,how_acquired
            FROM nba.rosters_daily
            WHERE season={SEASON}
            """,
        )
        games = _duck_rows(
            duck,
            """
            SELECT season,game_id,game_date,status,label,sub_label,
                   home_team_id,away_team_id
            FROM nba.schedule
            """,
        )
        counts["coverage"] = {
            "player_season_stats": [
                min(int(row["season"]) for row in player_seasons),
                max(int(row["season"]) for row in player_seasons),
            ] if player_seasons else [],
            "rosters_daily": [
                min(str(row["as_of_date"]) for row in rosters),
                max(str(row["as_of_date"]) for row in rosters),
            ] if rosters else [],
            "schedule_game_dates": [
                min(str(row["game_date"]) for row in games if row["game_date"]),
                max(str(row["game_date"]) for row in games if row["game_date"]),
            ] if any(row["game_date"] for row in games) else [],
        }
        log_memberships = _duck_rows(
            duck,
            """
            SELECT DISTINCT season,player_id,team_id
            FROM nba.player_game_logs
            WHERE team_id IS NOT NULL
            """,
        )
        with postgres.cursor() as cursor:
            def checkpoint(dataset: str, season: int, imported: int) -> None:
                cursor.execute(
                    """
                    UPDATE nba_sync_runs
                    SET checkpoint=%s::jsonb,counts=%s::jsonb
                    WHERE id=%s
                    """,
                    (
                        json.dumps({
                            "dataset": dataset,
                            "last_completed_season": season,
                            "rows_in_dataset": imported,
                        }),
                        json.dumps(counts),
                        run_id,
                    ),
                )
                postgres.commit()

            cursor.executemany(
                """
                INSERT INTO nba_players(
                    player_id,display_name,first_season,last_season,source
                ) VALUES (%s,%s,%s,%s,%s::jsonb)
                ON CONFLICT(player_id) DO UPDATE SET
                    display_name=EXCLUDED.display_name,
                    first_season=EXCLUDED.first_season,
                    last_season=EXCLUDED.last_season,
                    source=EXCLUDED.source,
                    updated_at=now()
                """,
                [
                    (
                        str(row["player_id"]),
                        str(row["name"]),
                        row["first_season"],
                        row["last_season"],
                        json.dumps({
                            "source": "llimllib/nba_data",
                            "catalog": CATALOG_URL,
                            "coverage_updated": SOURCE_UPDATED,
                        }),
                    )
                    for row in players
                ],
            )

            counts["unique_player_identities"] = len(players)

            season_rows: list[tuple[Any, ...]] = []
            memberships: list[tuple[Any, ...]] = []
            for row in player_seasons:
                player_id = str(row["player_id"])
                stats = dict(row)
                stats.pop("season")
                stats.pop("season_type")
                stats.pop("player_id")
                season_rows.append((
                    player_id,
                    row["season"],
                    row["season_type"],
                    str(row["team_id"]) if row["team_id"] is not None else None,
                    row["age"],
                    row["gp"],
                    row["min"],
                    json.dumps(stats),
                    "llimllib/nba_data",
                    None,
                ))
                if row["team_id"] is not None:
                    memberships.append((
                        player_id,
                        str(row["team_id"]),
                        row["season"],
                        row["season_type"],
                    ))
            cursor.executemany(
                """
                INSERT INTO nba_player_seasons(
                    player_id,season,season_type,team_id,age,gp,min,stats,
                    source,source_updated_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s)
                ON CONFLICT(player_id,season,season_type) DO UPDATE SET
                    team_id=EXCLUDED.team_id,age=EXCLUDED.age,gp=EXCLUDED.gp,
                    min=EXCLUDED.min,stats=EXCLUDED.stats,source=EXCLUDED.source,
                    source_updated_at=EXCLUDED.source_updated_at
                """,
                season_rows,
            )
            cursor.executemany(
                """
                INSERT INTO nba_team_memberships(
                    player_id,team_id,season,season_type
                ) VALUES (%s,%s,%s,%s)
                ON CONFLICT DO NOTHING
                """,
                memberships,
            )
            cursor.executemany(
                """
                INSERT INTO nba_team_memberships(
                    player_id,team_id,season,season_type
                ) VALUES (%s,%s,%s,'regular_season')
                ON CONFLICT DO NOTHING
                """,
                [
                    (
                        str(row["player_id"]),
                        str(row["team_id"]),
                        row["season"],
                    )
                    for row in log_memberships
                ],
            )
            counts["player_season_records"] = len(season_rows)
            counts["team_membership_records"] = len(memberships) + len(log_memberships)

            cursor.executemany(
                """
                INSERT INTO nba_team_seasons(
                    season,team_id,nba_abbreviation,full_name,is_nba,
                    conference,division,cup_group
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT(season,team_id) DO UPDATE SET
                    nba_abbreviation=EXCLUDED.nba_abbreviation,
                    full_name=EXCLUDED.full_name,is_nba=EXCLUDED.is_nba,
                    conference=EXCLUDED.conference,division=EXCLUDED.division,
                    cup_group=EXCLUDED.cup_group
                """,
                [
                    (
                        row["season"], str(row["team_id"]), row["nba_abbrev"],
                        row["full_name"], row["is_nba"], row["conference"],
                        row["division"], row["cup_group"],
                    )
                    for row in all_team_seasons
                ],
            )
            current_abbreviation_by_team_id = {
                team_id: abbreviation.lower()
                for abbreviation, team_id in TEAM_IDS.items()
            }

            cursor.executemany(
                """
                INSERT INTO nba_rosters_daily(
                    season,as_of_date,team_id,player_id,jersey_number,
                    position,two_way,how_acquired
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT(season,as_of_date,team_id,player_id) DO UPDATE SET
                    jersey_number=EXCLUDED.jersey_number,
                    position=EXCLUDED.position,two_way=EXCLUDED.two_way,
                    how_acquired=EXCLUDED.how_acquired
                """,
                [
                    (
                        row["season"],
                        row["as_of_date"],
                        str(row["team_id"]),
                        str(row["player_id"]),
                        row["num"],
                        row["position"],
                        bool(row["two_way"]),
                        row["how_acquired"],
                    )
                    for row in rosters
                ],
            )
            counts["daily_roster_snapshot_records"] = len(rosters)
            counts["team_count"] = len(team_seasons)
            cursor.execute(
                """
                UPDATE nba_players p
                SET position=r.position
                FROM nba_rosters_daily r
                WHERE r.player_id=p.player_id
                  AND r.season=2027
                  AND r.as_of_date=(
                      SELECT max(as_of_date) FROM nba_rosters_daily WHERE season=2027
                  )
                  AND r.position IS NOT NULL
                """
            )
            cursor.execute(
                """
                UPDATE nba_players p
                SET height_inches=COALESCE(
                        (s.stats->>'player_height_inches')::integer,p.height_inches
                    ),
                    weight_pounds=COALESCE(
                        (s.stats->>'player_weight')::integer,p.weight_pounds
                    ),
                    country=COALESCE(s.stats->>'country',p.country),
                    college=COALESCE(s.stats->>'college',p.college)
                FROM nba_player_seasons s
                WHERE s.player_id=p.player_id
                  AND s.season=2027 AND s.season_type='regular_season'
                """
            )

            cursor.executemany(
                """
                INSERT INTO nba_games(
                    season,game_id,game_date,status,label,sub_label,
                    home_team_id,away_team_id,source
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)
                ON CONFLICT(game_id) DO UPDATE SET
                    game_date=EXCLUDED.game_date,status=EXCLUDED.status,
                    label=EXCLUDED.label,sub_label=EXCLUDED.sub_label,
                    home_team_id=EXCLUDED.home_team_id,
                    away_team_id=EXCLUDED.away_team_id,source=EXCLUDED.source
                """,
                [
                    (
                        row["season"],
                        str(row["game_id"]),
                        row["game_date"],
                        row["status"],
                        row["label"],
                        row["sub_label"],
                        str(row["home_team_id"]) if row["home_team_id"] else None,
                        str(row["away_team_id"]) if row["away_team_id"] else None,
                        json.dumps({"source": "llimllib/nba_data", "dataset": "schedule"}),
                    )
                    for row in games
                ],
            )
            counts["imported_games"] = len(games)

            for season in _duck_seasons(duck, "player_game_logs"):
                imported = 0
                query = f"""
                    SELECT season,game_id,player_id,team_id,opp_team_id,game_date,
                           home,win,min,fgm,fga,fg_pct,fg3m,fg3a,fg3_pct,
                           ftm,fta,ft_pct,oreb,dreb,reb,ast,tov,stl,blk,pf,
                           pts,plus_minus,usg_pct,pie
                    FROM nba.player_game_logs WHERE season={season}
                """
                for batch in _duck_batches(duck, query):
                    cursor.executemany(
                        """
                        INSERT INTO nba_player_game_logs(
                            season,game_id,player_id,team_id,opponent_team_id,
                            game_date,stats,source
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb,%s)
                        ON CONFLICT(season,game_id,player_id) DO UPDATE SET
                            team_id=EXCLUDED.team_id,
                            opponent_team_id=EXCLUDED.opponent_team_id,
                            game_date=EXCLUDED.game_date,stats=EXCLUDED.stats,
                            source=EXCLUDED.source
                        """,
                        [
                            (
                                row["season"], str(row["game_id"]),
                                str(row["player_id"]),
                                str(row["team_id"]) if row["team_id"] else None,
                                str(row["opp_team_id"]) if row["opp_team_id"] else None,
                                row["game_date"],
                                json.dumps({
                                    key: value for key, value in row.items()
                                    if key not in (
                                        "season", "game_id", "player_id", "team_id",
                                        "opp_team_id", "game_date",
                                    )
                                }),
                                "llimllib/nba_data/player_game_logs",
                            )
                            for row in batch
                        ],
                    )
                    imported += len(batch)
                    counts["imported_player_game_logs"] = (
                        counts.get("imported_player_game_logs", 0) + len(batch)
                    )
                    checkpoint("player_game_logs", season, imported)
                checkpoint("player_game_logs", season, imported)

            for season in _duck_seasons(duck, "game_events"):
                imported = 0
                query = f"""
                    SELECT season,game_id,action_id,action_number,period,time,
                           team_id,person_id,action_type,sub_type,description,
                           shot_result,is_field_goal,shot_value,shot_distance,
                           x,y,pts,home_score,away_score
                    FROM nba.game_events WHERE season={season}
                """
                for batch in _duck_batches(duck, query):
                    cursor.executemany(
                        """
                        INSERT INTO nba_game_events(
                            season,game_id,action_id,action_number,period,time,
                            team_id,player_id,action_type,sub_type,description,
                            shot_result,is_field_goal,shot_value,shot_distance,
                            x,y,points,home_score,away_score,source
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,
                                  %s,%s,%s,%s,%s,%s,%s)
                        ON CONFLICT(season,game_id,action_id) DO UPDATE SET
                            action_number=EXCLUDED.action_number,
                            period=EXCLUDED.period,time=EXCLUDED.time,
                            team_id=EXCLUDED.team_id,player_id=EXCLUDED.player_id,
                            action_type=EXCLUDED.action_type,sub_type=EXCLUDED.sub_type,
                            description=EXCLUDED.description,
                            shot_result=EXCLUDED.shot_result,
                            is_field_goal=EXCLUDED.is_field_goal,
                            shot_value=EXCLUDED.shot_value,
                            shot_distance=EXCLUDED.shot_distance,x=EXCLUDED.x,
                            y=EXCLUDED.y,points=EXCLUDED.points,
                            home_score=EXCLUDED.home_score,away_score=EXCLUDED.away_score
                        """,
                        [
                            (
                                row["season"], str(row["game_id"]), row["action_id"],
                                row["action_number"], row["period"], row["time"],
                                str(row["team_id"]) if row["team_id"] else None,
                                str(row["person_id"]) if row["person_id"] else None,
                                row["action_type"], row["sub_type"], row["description"],
                                row["shot_result"], row["is_field_goal"], row["shot_value"],
                                row["shot_distance"], row["x"], row["y"], row["pts"],
                                row["home_score"], row["away_score"],
                                "llimllib/nba_data/game_events",
                            )
                            for row in batch
                        ],
                    )
                    imported += len(batch)
                    counts["imported_game_events"] = (
                        counts.get("imported_game_events", 0) + len(batch)
                    )
                    checkpoint("game_events", season, imported)
                checkpoint("game_events", season, imported)

            for season in _duck_seasons(duck, "game_rotations"):
                imported = 0
                query = f"""
                    SELECT season,game_id,team_id,player_id,period,in_time,
                           out_time,pts,plus_minus
                    FROM nba.game_rotations WHERE season={season}
                """
                for batch in _duck_batches(duck, query):
                    cursor.executemany(
                        """
                        INSERT INTO nba_game_rotations(
                            season,game_id,team_id,player_id,period,in_time,
                            out_time,points,plus_minus,source
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                        ON CONFLICT(season,game_id,player_id,period,in_time)
                        DO UPDATE SET team_id=EXCLUDED.team_id,
                            out_time=EXCLUDED.out_time,points=EXCLUDED.points,
                            plus_minus=EXCLUDED.plus_minus
                        """,
                        [
                            (
                                row["season"], str(row["game_id"]),
                                str(row["team_id"]) if row["team_id"] else None,
                                str(row["player_id"]), row["period"], row["in_time"],
                                row["out_time"], row["pts"], row["plus_minus"],
                                "llimllib/nba_data/game_rotations",
                            )
                            for row in batch
                        ],
                    )
                    imported += len(batch)
                    counts["imported_rotations"] = (
                        counts.get("imported_rotations", 0) + len(batch)
                    )
                    checkpoint("game_rotations", season, imported)
                checkpoint("game_rotations", season, imported)

            availability_count = 0
            for batch in _duck_batches(
                duck,
                """
                SELECT season,game_id,team_id,player_id,status,reason,comment,played
                FROM nba.player_game_status ORDER BY season
                """,
            ):
                cursor.executemany(
                    """
                    INSERT INTO nba_player_availability(
                        season,game_id,team_id,player_id,report_time,status,
                        reason,detail,played,source
                    ) VALUES (%s,%s,%s,%s,NULL,%s,%s,%s,%s,%s)
                    ON CONFLICT DO NOTHING
                    """,
                    [
                        (
                            row["season"], str(row["game_id"]),
                            str(row["team_id"]) if row["team_id"] else None,
                            str(row["player_id"]), row["status"], row["reason"],
                            row["comment"], row["played"],
                            "llimllib/nba_data/player_game_status",
                        )
                        for row in batch
                    ],
                )
                availability_count += len(batch)
                counts["availability_records"] = availability_count
                checkpoint("player_game_status", int(batch[-1]["season"]), availability_count)

            injury_count = 0
            for batch in _duck_batches(
                duck,
                """
                SELECT season,game_id,game_date,team_id,player_id,report_time,
                       status,reason,detail
                FROM nba.injury_report ORDER BY season
                """,
            ):
                cursor.executemany(
                    """
                    INSERT INTO nba_player_availability(
                        season,game_id,team_id,player_id,report_time,status,
                        reason,detail,played,source
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,NULL,%s)
                    ON CONFLICT DO NOTHING
                    """,
                    [
                        (
                            row["season"], str(row["game_id"]),
                            str(row["team_id"]) if row["team_id"] else None,
                            str(row["player_id"]), row["report_time"], row["status"],
                            row["reason"], row["detail"],
                            "llimllib/nba_data/injury_report",
                        )
                        for row in batch
                    ],
                )
                injury_count += len(batch)
                counts["availability_records"] = availability_count + injury_count
                checkpoint(
                    "injury_report",
                    int(batch[-1]["season"]),
                    injury_count,
                )

            # Import published CC BY 4.0 BoxScore Lab rows and reconcile exact names.
            box_rows, box_error = _download_csv_optional(BOX_SCORE_URL)
            source_failures: dict[str, str] = {}
            if box_error:
                source_failures["boxscorelab"] = box_error
            player_ids = {str(row["player_id"]) for row in players}
            player_ids_by_name: dict[str, list[str]] = {}
            for row in players:
                player_ids_by_name.setdefault(
                    _normalize_name(str(row["name"])), []
                ).append(str(row["player_id"]))
            box_enrichment = 0
            for box_row in box_rows:
                box_player_id = _resolve_player_id(
                    box_row.get("player_id"),
                    str(box_row.get("player_name", "")),
                    player_ids,
                    player_ids_by_name,
                )
                if box_player_id is None:
                    continue
                cursor.execute(
                    """
                    UPDATE nba_player_seasons
                    SET stats=stats || %s::jsonb,
                        source_updated_at=now()
                    WHERE player_id=%s AND season=2027 AND season_type='regular_season'
                    """,
                    (
                        json.dumps({
                            "boxscorelab": box_row,
                            "boxscorelab_url": BOX_SCORE_URL,
                        }),
                        box_player_id,
                    ),
                )
                box_enrichment += cursor.rowcount
            counts["boxscorelab_enriched_players"] = box_enrichment

            # Import draft-combine measurements, resolving only exact normalized names.
            combine_rows, combine_error = _download_csv_optional(COMBINE_URL)
            if combine_error:
                source_failures["combine"] = combine_error
            combine_imported = 0
            for combine_row in combine_rows:
                combine_player_id = _resolve_player_id(
                    combine_row.get("player_id"),
                    str(combine_row.get("player", "")),
                    player_ids,
                    player_ids_by_name,
                )
                if combine_player_id is None:
                    continue
                cursor.execute(
                    """
                    INSERT INTO nba_combine_measurements(
                        player_id,display_name,combine_year,position,
                        height_wo_shoes,height_w_shoes,wingspan,standing_reach,
                        weight_pounds,source_name,source_url,source_json
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)
                    ON CONFLICT(player_id,combine_year) DO UPDATE SET
                        position=EXCLUDED.position,
                        height_wo_shoes=EXCLUDED.height_wo_shoes,
                        height_w_shoes=EXCLUDED.height_w_shoes,
                        wingspan=EXCLUDED.wingspan,
                        standing_reach=EXCLUDED.standing_reach,
                        weight_pounds=EXCLUDED.weight_pounds,
                        source_json=EXCLUDED.source_json,updated_at=now()
                    """,
                    (
                        combine_player_id, str(combine_row["player"]),
                        _number(combine_row["combine_year"]),
                        combine_row["position"],
                        _number(combine_row.get("height_wo_shoes")),
                        _number(combine_row.get("height_w_shoes")),
                        _number(combine_row.get("wingspan")),
                        _number(combine_row.get("standing_reach")),
                        _number(combine_row.get("weight")),
                        "ismayc/nba-season-data", COMBINE_URL,
                        json.dumps(combine_row),
                    ),
                )
                combine_imported += 1
            counts["physical_measurement_records"] = combine_imported
            counts["source_failures"] = source_failures

            # Derive versioned, reproducible in-engine ratings.
            cursor.execute(
                """
                SELECT DISTINCT ON (ps.player_id)
                       ps.player_id,ps.season,ps.stats,ps.gp,ps.min,
                       c.height_wo_shoes,c.height_w_shoes,c.wingspan,
                       c.standing_reach,c.weight_pounds,c.position
                FROM nba_player_seasons ps
                LEFT JOIN LATERAL (
                    SELECT height_wo_shoes,height_w_shoes,wingspan,
                           standing_reach,weight_pounds,position
                    FROM nba_combine_measurements cm
                    WHERE cm.player_id=ps.player_id
                    ORDER BY cm.combine_year DESC LIMIT 1
                ) c ON TRUE
                WHERE ps.season_type='regular_season'
                ORDER BY ps.player_id,ps.season DESC
                """
            )
            profile_rows = cursor.fetchall()
            profile_count = 0
            for profile_row in profile_rows:
                (
                    player_id,
                    source_season,
                    raw_stats,
                    gp,
                    minutes,
                    height_wo,
                    height_w,
                    wingspan,
                    reach,
                    weight,
                    position,
                ) = profile_row
                stats = raw_stats if isinstance(raw_stats, dict) else json.loads(raw_stats)
                box = stats.get("boxscorelab") or {}
                ts = _number(stats.get("ts_pct"))
                fg2 = _number(stats.get("fg2_pct"))
                fg3 = _number(stats.get("fg3_pct"))
                ft = _number(stats.get("ft_pct"))
                usg = _number(stats.get("usg_pct"))
                ast_pct = _number(stats.get("ast_pct"))
                ast_to = _number(stats.get("ast_to"))
                tov_pct = _number(stats.get("tm_tov_pct"))
                reb_pct = _number(stats.get("reb_pct"))
                dreb_pct = _number(stats.get("dreb_pct"))
                pct_stl = _number(stats.get("pct_stl"))
                pct_blk = _number(stats.get("pct_blk"))
                def_rating = _number(stats.get("def_rating"))

                if box:
                    ts = _number(box.get("ts_pct")) if box.get("ts_pct") is not None else ts
                    fg2 = _number(box.get("two_point_pct")) or fg2
                    fg3 = _number(box.get("three_point_pct")) or fg3
                    ft = _number(box.get("free_throw_pct")) or ft
                    usg = _number(box.get("usage_rate")) or usg
                    ast_pct = _number(box.get("ast_pct")) or ast_pct
                    tov_pct = _number(box.get("tov_pct")) or tov_pct
                    reb_pct = _number(box.get("reb_pct")) or reb_pct

                finishing = _clamp(
                    (fg2 or 0) * 100 * 0.55 + (ts or 0) * 100 * 0.45
                )
                rim = _clamp(finishing)
                mid = _clamp((fg2 or 0.50) * 100)
                three = _clamp((fg3 or 0.35) * 100)
                free_throw = _clamp((ft or 0.75) * 100)
                ball_handling = _clamp(50 + ((usg or 0.20) - 0.20) * 180
                                       + ((ast_pct or 0.15) - 0.15) * 120)
                passing = _clamp(50 + ((ast_pct or 0.15) - 0.15) * 220
                                 - ((tov_pct or 0.12) - 0.12) * 90)
                offensive_rebound = _clamp(
                    50 + ((_number(stats.get("oreb_pct")) or 0) * 100 - 7) * 4
                )
                defensive_rebound = _clamp(50 + ((dreb_pct or reb_pct or 0.12) * 100 - 12) * 3)
                steals = _clamp(50 + ((pct_stl or 0.015) * 100 - 1.5) * 15)
                blocks = _clamp(50 + ((pct_blk or 0.015) * 100 - 1.5) * 15)
                interior = _clamp(50 + blocks * 0.25 + defensive_rebound * 0.25
                                  - ((def_rating or 112) - 112) * 1.1)
                perimeter = _clamp(50 + steals * 0.25 + ((def_rating or 112) - 112) * -0.9)
                defense = _clamp((interior + perimeter) / 2)

                sample = int(gp or 0)
                measured_weight = _number(weight)
                measured_reach = _number(reach)
                strength = (
                    _clamp(50 + (measured_weight - 210) * 0.35)
                    if measured_weight is not None else 50
                )
                speed = (
                    _clamp(72 + (measured_reach - 102) * 0.15
                           - (measured_weight - 210) * 0.08)
                    if measured_reach is not None and measured_weight is not None
                    else 50
                )
                acceleration = (
                    _clamp(72 - (measured_weight - 210) * 0.05)
                    if measured_weight is not None else 50
                )
                stamina = _clamp(55 + min(35, sample * 0.45)
                                 + min(10, ((_number(minutes) or 0) / max(1, sample)) / 38 * 10))

                profile = {
                    "rim_shooting": rim,
                    "midrange_shooting": mid,
                    "three_point_shooting": three,
                    "free_throw_shooting": free_throw,
                    "ball_handling": ball_handling,
                    "passing": passing,
                    "offensive_rebounding": offensive_rebound,
                    "defensive_rebounding": defensive_rebound,
                    "defense": defense,
                    "usage": _clamp((usg or 0.20) * 100),
                    "stamina": stamina,
                    "decision_making": _clamp(50 + ((ast_to or 1.5) - 1.5) * 12
                                             - ((tov_pct or 0.12) - 0.12) * 100),
                    "offensive_awareness": _clamp(50 + ((ts or 0.55) - 0.55) * 120),
                    "defensive_awareness": defense,
                    "perimeter_defense": perimeter,
                    "interior_defense": interior,
                    "steal": steals,
                    "shot_block": blocks,
                    "strength": strength,
                    "speed": speed,
                    "acceleration": acceleration,
                    "height_inches": _number(height_w or height_wo),
                    "weight_pounds": _number(weight),
                    "wingspan_inches": _number(wingspan),
                    "position": position,
                }
                sample_confidence = (
                    _clamp(min(95, 35 + sample * 2.0)) if sample else 0
                )
                rating_fields = (
                    "rim_shooting", "midrange_shooting", "three_point_shooting",
                    "free_throw_shooting", "ball_handling", "passing",
                    "offensive_rebounding", "defensive_rebounding", "defense",
                    "usage", "stamina", "decision_making", "offensive_awareness",
                    "defensive_awareness", "perimeter_defense", "interior_defense",
                    "steal", "shot_block",
                )
                rating_confidence = {
                    field: sample_confidence / 100 for field in rating_fields
                }
                physical_confidence = {
                    field: (
                        1.0
                        if profile[field] is not None
                        and field in ("height_inches", "weight_pounds", "wingspan_inches")
                        else sample_confidence / 200
                        if (
                            field in ("strength", "acceleration")
                            and measured_weight is not None
                        ) or (
                            field == "speed"
                            and measured_weight is not None
                            and measured_reach is not None
                        )
                        else 0.0
                    )
                    for field in (
                        "height_inches", "weight_pounds", "wingspan_inches",
                        "strength", "speed", "acceleration",
                    )
                }
                source_statistics = {
                    field: stats.get(field)
                    for field in (
                        "poss", "pts", "fg2_pct", "fg3_pct", "ft_pct",
                        "usg_pct", "ast_pct", "ast_to", "tm_tov_pct",
                        "oreb_pct", "dreb_pct", "reb_pct", "pct_stl",
                        "pct_blk", "def_rating", "ts_pct",
                    )
                }
                if box:
                    source_statistics["boxscorelab"] = box
                cursor.execute(
                    """
                    INSERT INTO nba_player_profiles(
                        player_id,profile,source,model_version,confidence,
                        sample_size,calculated_at
                    ) VALUES (%s,%s::jsonb,%s::jsonb,%s,%s,%s,now())
                    ON CONFLICT(player_id) DO UPDATE SET
                        profile=EXCLUDED.profile,source=EXCLUDED.source,
                        model_version=EXCLUDED.model_version,
                        confidence=EXCLUDED.confidence,
                        sample_size=EXCLUDED.sample_size,calculated_at=now()
                    """,
                    (
                        player_id,
                        json.dumps(profile),
                        json.dumps({
                            "nba_player_seasons": str(source_season),
                            "combine": bool(wingspan or weight or height_wo),
                            "boxscorelab": bool(box),
                            "formula_version": PROFILE_VERSION,
                            "source_statistics": source_statistics,
                            "rating_confidence": rating_confidence,
                            "physical_estimate_confidence": physical_confidence,
                            "sample_size_games": sample,
                            "calculated_at": datetime.now(UTC).isoformat(),
                            "estimates": {
                                "rim_shooting": (
                                    "proxied from two-point and true-shooting percentage"
                                ),
                                "midrange_shooting": (
                                    "proxied from overall two-point percentage"
                                ),
                                "speed": (
                                    "estimated from combine standing reach and weight"
                                    if measured_weight is not None
                                    and measured_reach is not None
                                    else "neutral due to missing validated speed measurements"
                                ),
                                "acceleration": (
                                    "estimated from combine weight"
                                    if measured_weight is not None
                                    else (
                                        "neutral due to missing validated "
                                        "acceleration measurements"
                                    )
                                ),
                                "strength": (
                                    "estimated from combine weight"
                                    if measured_weight is not None
                                    else "neutral due to missing weight measurements"
                                ),
                            },
                        }),
                        PROFILE_VERSION,
                        sample_confidence / 100,
                        sample,
                    ),
                )
                profile_count += 1
            counts["derived_player_profiles"] = profile_count

            # Publish real current rosters into the runtime player/roster tables.
            latest_by_team: dict[str, list[tuple[str, str, bool, str, str]]] = {}
            cursor.execute(
                """
                SELECT r.team_id,r.player_id,r.position,r.two_way,p.display_name,
                       COALESCE(injury.status,'Available')
                FROM nba_rosters_daily r
                JOIN nba_players p ON p.player_id=r.player_id
                LEFT JOIN LATERAL (
                    SELECT a.status
                    FROM nba_player_availability a
                    WHERE a.player_id=r.player_id AND a.team_id=r.team_id
                      AND a.season=2027
                      AND a.source='llimllib/nba_data/injury_report'
                    ORDER BY a.report_time DESC
                    LIMIT 1
                ) injury ON TRUE
                WHERE r.season=2027
                  AND r.as_of_date=(SELECT max(as_of_date) FROM nba_rosters_daily WHERE season=2027)
                """
            )
            for (
                team_id,
                player_id,
                position,
                two_way,
                name,
                availability_status,
            ) in cursor.fetchall():
                abbreviation = current_abbreviation_by_team_id.get(str(team_id))
                if abbreviation is not None:
                    latest_by_team.setdefault(abbreviation.lower(), []).append(
                        (
                            str(player_id),
                            str(name),
                            bool(two_way),
                            str(position or ""),
                            str(availability_status),
                        )
                    )

            cursor.execute(
                "DELETE FROM rosters WHERE world_id=%s AND season_id=%s",
                (world_id, season_id),
            )
            for team_abbr, roster in latest_by_team.items():
                canonical_team_id = next(
                    (team_id for abbreviation, team_id in TEAM_IDS.items()
                     if abbreviation.lower() == team_abbr),
                    None,
                )
                if canonical_team_id is None:
                    continue
                for _order, (
                    player_id, name, two_way, position, availability_status
                ) in enumerate(roster):
                    cursor.execute(
                        """
                        SELECT profile FROM nba_player_profiles WHERE player_id=%s
                        """,
                        (player_id,),
                    )
                    published_profile_row = cursor.fetchone()
                    profile = (
                        published_profile_row[0]
                        if published_profile_row
                        else {**NEUTRAL_PROFILE, "position": position}
                    )
                    if isinstance(profile, str):
                        profile = json.loads(profile)
                    profile["id"] = player_id
                    profile["name"] = name
                    profile["position"] = profile.get("position") or position
                    profile["available"] = availability_status.lower() not in {
                        "out", "inactive", "suspended",
                    }
                    profile["two_way"] = two_way
                    if published_profile_row is None:
                        cursor.execute(
                            """
                            INSERT INTO nba_player_profiles(
                                player_id,profile,source,model_version,
                                confidence,sample_size
                            ) VALUES (%s,%s::jsonb,%s::jsonb,%s,0,0)
                            ON CONFLICT(player_id) DO NOTHING
                            """,
                            (
                                player_id,
                                json.dumps(profile),
                                json.dumps({
                                    "source": "neutral-estimate",
                                    "reason": "no current-season statistical record",
                                    "measurement_status": "missing",
                                }),
                                PROFILE_VERSION,
                            ),
                        )
                        profile_count += 1
                    cursor.execute(
                        """
                        INSERT INTO players(id,display_name,profile)
                        VALUES (%s,%s,%s::jsonb)
                        ON CONFLICT(id) DO UPDATE SET
                            display_name=EXCLUDED.display_name,profile=EXCLUDED.profile
                        """,
                        (player_id, name, json.dumps(profile)),
                    )
                    # The latest roster is complete; the exact starter set is
                    # derived from profile usage and rotations. The first pass
                    # chooses the five highest-usage eligible players.
                # Re-query usage deterministically for the starter set.
                usage_by_player: dict[str, int] = {}
                for (
                    player_id,
                    _name,
                    _two_way,
                    _position,
                    _availability_status,
                ) in roster:
                    cursor.execute(
                        "SELECT COALESCE((profile->>'usage')::int,50) "
                        "FROM nba_player_profiles WHERE player_id=%s",
                        (player_id,),
                    )
                    usage_row = cursor.fetchone()
                    usage_by_player[player_id] = int(usage_row[0]) if usage_row else 50
                starter_candidates = [
                    item for item in roster
                    if item[4].lower() not in {"out", "inactive", "suspended"}
                ]
                starter_candidates.sort(
                    key=lambda item: usage_by_player[item[0]],
                    reverse=True,
                )
                if len(starter_candidates) < 5:
                    starter_candidates += [
                        item for item in roster
                        if item not in starter_candidates
                    ][:5 - len(starter_candidates)]
                starter_ids = {item[0] for item in starter_candidates[:5]}
                for order, (
                    player_id, _name, two_way, _position, availability_status
                ) in enumerate(roster):
                    cursor.execute(
                        """
                        INSERT INTO rosters(
                            world_id,season_id,team_id,player_id,roster_order,starter,
                            two_way,availability_status
                        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                        ON CONFLICT(world_id,season_id,team_id,player_id) DO UPDATE SET
                            roster_order=EXCLUDED.roster_order,starter=EXCLUDED.starter,
                            two_way=EXCLUDED.two_way,
                            availability_status=EXCLUDED.availability_status
                        """,
                        (
                            world_id, season_id, team_abbr, player_id, order,
                            player_id in starter_ids, two_way, availability_status,
                        ),
                    )

            counts["derived_player_profiles"] = profile_count

            # Asset manifest provenance.
            default_manifest_path = (
                Path(__file__).resolve().parents[3]
                / "frontend/public/nba/logo-manifest.json"
            )
            logo_manifest_path = Path(os.environ.get(
                "BASKETBALL_SIM_LOGO_MANIFEST",
                str(default_manifest_path),
            ))
            with logo_manifest_path.open(encoding="utf-8") as manifest_file:
                logo_manifest = json.load(manifest_file)
            manifest_teams = logo_manifest.get("teams", [])
            manifest_map = {
                str(team["abbreviation"]).upper(): str(team["team_id"])
                for team in manifest_teams
            }
            if len(manifest_teams) != 30 or manifest_map != TEAM_IDS:
                raise RuntimeError("NBA logo manifest does not map all 30 canonical teams")
            for team in manifest_teams:
                cursor.execute(
                    """
                    INSERT INTO nba_asset_manifest(
                        team_id,abbreviation,display_name,asset_path,
                        source_url,source_repository,source_filename,
                        sha256,rights_status
                    ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    ON CONFLICT(team_id) DO UPDATE SET
                        abbreviation=EXCLUDED.abbreviation,
                        display_name=EXCLUDED.display_name,
                        asset_path=EXCLUDED.asset_path,
                        source_url=EXCLUDED.source_url,
                        source_repository=EXCLUDED.source_repository,
                        source_filename=EXCLUDED.source_filename,
                        sha256=EXCLUDED.sha256,
                        rights_status=EXCLUDED.rights_status,updated_at=now()
                    """,
                    (
                        team["team_id"], team["abbreviation"], team["display_name"],
                        team["asset_path"], team["original_source_url"],
                        team["primary_source_repo"], "NBA.zip",
                        team["sha256"], team["rights_status"],
                    ),
                )
            counts["logo_count"] = len(manifest_teams)
            combine_years = [
                int(year) for row in combine_rows
                if (year := _number(row.get("combine_year"))) is not None
            ]
            counts["coverage"]["combine_years"] = (
                [min(combine_years), max(combine_years)] if combine_years else []
            )
            if not box_error:
                counts["coverage"]["boxscorelab_season"] = SEASON

            cursor.execute(
                """
                SELECT
                    (SELECT count(*) FROM nba_players),
                    (SELECT count(*) FROM nba_player_seasons),
                    (SELECT count(*) FROM nba_team_memberships),
                    (SELECT count(*) FROM nba_rosters_daily),
                    (SELECT count(*) FROM nba_rosters_daily
                     WHERE season=2027 AND as_of_date=(
                         SELECT max(as_of_date) FROM nba_rosters_daily WHERE season=2027
                     )),
                    (SELECT count(*) FROM nba_games),
                    (SELECT count(*) FROM nba_player_game_logs),
                    (SELECT count(*) FROM nba_game_events),
                    (SELECT count(*) FROM nba_game_rotations),
                    (SELECT count(*) FROM nba_player_availability),
                    (SELECT count(*) FROM nba_combine_measurements),
                    (SELECT count(*) FROM nba_player_profiles),
                    (SELECT count(*) FROM nba_asset_manifest),
                    (SELECT count(*) FROM nba_team_seasons WHERE season=2027 AND is_nba)
                """
            )
            actual_counts = cursor.fetchone()
            if actual_counts is None:
                raise RuntimeError("Could not verify imported NBA database counts")
            count_names = (
                "unique_player_identities",
                "player_season_records",
                "team_membership_records",
                "daily_roster_snapshot_records",
                "current_roster_memberships",
                "imported_games",
                "imported_player_game_logs",
                "imported_game_events",
                "imported_rotations",
                "availability_records",
                "physical_measurement_records",
                "derived_player_profiles",
                "logo_count",
                "team_count",
            )
            counts.update(dict(zip(count_names, actual_counts, strict=True)))

            cursor.execute(
                """
                UPDATE nba_sync_runs
                SET status='completed',checkpoint=%s::jsonb,
                    counts=%s::jsonb,finished_at=now()
                WHERE id=%s
                """,
                (json.dumps({"season": SEASON, "completed": True}),
                 json.dumps(counts), run_id),
            )
        postgres.commit()
        counts["team_count"] = len(team_seasons)
        return counts
    except Exception as error:
        try:
            with connect() as postgres:
                with postgres.cursor() as cursor:
                    cursor.execute(
                        """
                        UPDATE nba_sync_runs
                        SET status='failed',error=%s,finished_at=now()
                        WHERE id=%s
                        """,
                        (str(error), run_id),
                    )
        except Exception as status_error:
            error.add_note(f"Could not record synchronization failure: {status_error}")
        raise
    finally:
        if duck is not None:
            duck.close()
        postgres_context.__exit__(*sys.exc_info())


def synchronize_command() -> None:
    world_id = os.environ.get("BASKETBALL_SIM_WORLD_ID", "fictional-nba-world-1")
    season_id = os.environ.get("BASKETBALL_SIM_SEASON_ID", "fictional-nba-2026-27")
    result = synchronize_nba_data(world_id, season_id)
    print(json.dumps(result, sort_keys=True))


def rederive_profiles_command() -> None:
    argparse.ArgumentParser(
        description="Rebuild player profiles from imported NBA data."
    ).parse_args()
    world_id = os.environ.get("BASKETBALL_SIM_WORLD_ID", "fictional-nba-world-1")
    season_id = os.environ.get("BASKETBALL_SIM_SEASON_ID", "fictional-nba-2026-27")
    result = rederive_persisted_profiles(world_id, season_id)
    print(json.dumps(result, sort_keys=True))
