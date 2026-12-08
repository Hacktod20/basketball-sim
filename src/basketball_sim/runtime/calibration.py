"""Reproducible NBA-history calibration experiments for the spatial engine."""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import resource
import statistics
import time
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from basketball_sim.domain.match import (
    EventType,
    MatchInputs,
    PlayerProfile,
    TeamProfile,
)
from basketball_sim.domain.spatial import (
    ENGINE_VERSION,
    SpatialTuning,
    simulate_spatial_game,
)
from basketball_sim.runtime.database import connect

TRAIN_SEASONS = (2010, 2019)
VALIDATION_SEASONS = (2021, 2026)
FIT_METRICS = (
    "points",
    "possessions",
    "offensive_rating",
    "field_goal_attempts",
    "field_goal_pct",
    "two_point_attempts",
    "two_point_pct",
    "three_point_attempts",
    "three_point_pct",
    "free_throw_attempts",
    "free_throw_pct",
    "turnovers",
    "offensive_rebounds",
    "defensive_rebounds",
    "rebounds",
    "assists",
    "fouls",
    "player_points",
    "player_minutes",
    "player_usage",
    "player_rebounds",
    "player_assists",
)


@dataclass(frozen=True, slots=True)
class TeamGame:
    season: int
    game_id: str
    team_id: str
    opponent_team_id: str
    points: float
    possessions: float
    field_goal_attempts: float
    field_goal_pct: float | None
    two_point_attempts: float
    two_point_pct: float | None
    three_point_attempts: float
    three_point_pct: float | None
    free_throw_attempts: float
    free_throw_pct: float | None
    turnovers: float
    offensive_rebounds: float
    defensive_rebounds: float
    rebounds: float
    assists: float
    fouls: float
    offensive_rating: float
    source: str


def _summary(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {
            "n": 0,
            "mean": None,
            "stddev": None,
            "q10": None,
            "q50": None,
            "q90": None,
        }
    ordered = sorted(values)

    def quantile(fraction: float) -> float:
        position = (len(ordered) - 1) * fraction
        lower = math.floor(position)
        upper = math.ceil(position)
        if lower == upper:
            return ordered[lower]
        return ordered[lower] + (ordered[upper] - ordered[lower]) * (
            position - lower
        )

    return {
        "n": len(values),
        "mean": statistics.fmean(values),
        "stddev": statistics.pstdev(values) if len(values) > 1 else 0.0,
        "q10": quantile(0.10),
        "q50": quantile(0.50),
        "q90": quantile(0.90),
    }


def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator > 0 else None


def _historical_data(
    season_range: tuple[int, int],
) -> tuple[list[TeamGame], list[dict[str, float]], dict[str, Any]]:
    low, high = season_range
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            WITH team_games AS (
                SELECT season,game_id,team_id,
                       min(opponent_team_id) AS opponent_team_id,
                       sum(coalesce((stats->>$$pts$$)::double precision,0)) AS points,
                       sum(coalesce((stats->>$$fga$$)::double precision,0)) AS fga,
                       sum(coalesce((stats->>$$fgm$$)::double precision,0)) AS fgm,
                       sum(coalesce((stats->>$$fg3a$$)::double precision,0)) AS fg3a,
                       sum(coalesce((stats->>$$fg3m$$)::double precision,0)) AS fg3m,
                       sum(coalesce((stats->>$$fta$$)::double precision,0)) AS fta,
                       sum(coalesce((stats->>$$ftm$$)::double precision,0)) AS ftm,
                       sum(coalesce((stats->>$$tov$$)::double precision,0)) AS tov,
                       sum(coalesce((stats->>$$oreb$$)::double precision,0)) AS oreb,
                       sum(coalesce((stats->>$$dreb$$)::double precision,0)) AS dreb,
                       sum(coalesce((stats->>$$reb$$)::double precision,0)) AS reb,
                       sum(coalesce((stats->>$$ast$$)::double precision,0)) AS ast,
                       sum(coalesce((stats->>$$pf$$)::double precision,0)) AS pf
                FROM nba_player_game_logs
                WHERE season BETWEEN %s AND %s
                  AND left(game_id,3)=$$002$$
                  AND team_id IS NOT NULL AND opponent_team_id IS NOT NULL
                GROUP BY season,game_id,team_id
            )
            SELECT season,game_id,team_id,opponent_team_id,points,fga,fgm,
                   fg3a,fg3m,fta,ftm,tov,oreb,dreb,reb,ast,pf,
                   fga + 0.44 * fta - oreb + tov AS possessions
            FROM team_games
            WHERE fga + 0.44 * fta - oreb + tov > 0
            ORDER BY season,game_id,team_id
            """,
            (low, high),
        )
        raw_rows = cursor.fetchall()
        cursor.execute(
            """
            SELECT season,min(game_date),max(game_date),count(*),
                   count(DISTINCT game_id)
            FROM nba_player_game_logs
            WHERE season BETWEEN %s AND %s AND left(game_id,3)=$$002$$
            GROUP BY season ORDER BY season
            """,
            (low, high),
        )
        game_log_coverage = cursor.fetchall()
        cursor.execute(
            """
            SELECT count(*),count(DISTINCT game_id)
            FROM nba_game_events
            WHERE season BETWEEN %s AND %s
            """,
            (low, high),
        )
        pbp_coverage_row = cursor.fetchone()
        cursor.execute(
            """
            WITH team_games AS (
                SELECT season,game_id,team_id,
                       sum(coalesce((stats->>$$fga$$)::double precision,0)
                           + 0.44 * coalesce((stats->>$$fta$$)::double precision,0)
                           - coalesce((stats->>$$oreb$$)::double precision,0)
                           + coalesce((stats->>$$tov$$)::double precision,0)) AS possessions
                FROM nba_player_game_logs
                WHERE season BETWEEN %s AND %s AND left(game_id,3)=$$002$$
                GROUP BY season,game_id,team_id
            )
            SELECT l.season,l.game_id,l.player_id,l.team_id,
                   coalesce((l.stats->>$$pts$$)::double precision,0),
                   coalesce((l.stats->>$$min$$)::double precision,0),
                   coalesce((l.stats->>$$fga$$)::double precision,0),
                   coalesce((l.stats->>$$fta$$)::double precision,0),
                   coalesce((l.stats->>$$tov$$)::double precision,0),
                   coalesce((l.stats->>$$reb$$)::double precision,0),
                   coalesce((l.stats->>$$ast$$)::double precision,0),
                   coalesce(t.possessions,0)
            FROM nba_player_game_logs l
            JOIN team_games t USING(season,game_id,team_id)
            WHERE l.season BETWEEN %s AND %s
              AND left(l.game_id,3)=$$002$$
              AND coalesce((l.stats->>$$min$$)::double precision,0)>0
            """,
            (low, high, low, high),
        )
        player_rows = cursor.fetchall()

    team_games: list[TeamGame] = []
    for row in raw_rows:
        (
            season, game_id, team_id, opponent_id, points, fga, fgm,
            fg3a, fg3m, fta, ftm, tov, oreb, dreb, rebounds, assists,
            fouls, possessions,
        ) = row
        two_attempts = float(fga - fg3a)
        team_games.append(TeamGame(
            season=int(season),
            game_id=str(game_id),
            team_id=str(team_id),
            opponent_team_id=str(opponent_id),
            points=float(points),
            possessions=float(possessions),
            field_goal_attempts=float(fga),
            field_goal_pct=_ratio(float(fgm), float(fga)),
            two_point_attempts=two_attempts,
            two_point_pct=_ratio(float(fgm - fg3m), two_attempts),
            three_point_attempts=float(fg3a),
            three_point_pct=_ratio(float(fg3m), float(fg3a)),
            free_throw_attempts=float(fta),
            free_throw_pct=_ratio(float(ftm), float(fta)),
            turnovers=float(tov),
            offensive_rebounds=float(oreb),
            defensive_rebounds=float(dreb),
            rebounds=float(rebounds),
            assists=float(assists),
            fouls=float(fouls),
            offensive_rating=float(points) / float(possessions) * 100,
            source="nba_player_game_logs (002 regular-season game IDs)",
        ))

    player_samples = [
        {
            "points": float(row[4]),
            "minutes": float(row[5]),
            "usage": (
                float(row[6]) + 0.44 * float(row[7]) + float(row[8])
            ) / float(row[11]) if row[11] else 0.0,
            "rebounds": float(row[9]),
            "assists": float(row[10]),
        }
        for row in player_rows
    ]
    coverage = {
        "player_game_logs_by_season": [
            {
                "season": int(row[0]),
                "first_game_date": row[1].isoformat() if row[1] else None,
                "last_game_date": row[2].isoformat() if row[2] else None,
                "player_game_rows": int(row[3]),
                "regular_season_games": int(row[4]),
            }
            for row in game_log_coverage
        ],
        "play_by_play_rows": int(pbp_coverage_row[0]) if pbp_coverage_row else 0,
        "play_by_play_games": int(pbp_coverage_row[1]) if pbp_coverage_row else 0,
    }
    return team_games, player_samples, coverage


def _historical_metrics(
    team_games: list[TeamGame],
    player_samples: list[dict[str, float]],
) -> dict[str, list[float]]:
    metrics: dict[str, list[float]] = {
        key: [] for key in (
            "points", "possessions", "offensive_rating", "field_goal_attempts",
            "field_goal_pct", "two_point_attempts", "two_point_pct",
            "three_point_attempts", "three_point_pct", "free_throw_attempts",
            "free_throw_pct", "turnovers", "offensive_rebounds",
            "defensive_rebounds", "rebounds", "assists", "fouls",
        )
    }
    for row in team_games:
        for metric in metrics:
            value = getattr(row, metric)
            if value is not None:
                metrics[metric].append(float(value))
    for key in ("points", "minutes", "usage", "rebounds", "assists"):
        metrics[f"player_{key}"] = [
            sample[key] for sample in player_samples
        ]
    return metrics


def _load_runtime_teams() -> list[TeamProfile]:
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT t.id,t.display_name,r.player_id,p.display_name,p.profile,
                   r.starter,r.availability_status,r.two_way,r.roster_order
            FROM teams t
            JOIN rosters r ON r.world_id=t.world_id AND r.team_id=t.id
            JOIN players p ON p.id=r.player_id
            WHERE t.world_id=%s AND r.season_id=%s
            ORDER BY t.id,r.roster_order
            """,
            (
                os.environ.get(
                    "BASKETBALL_SIM_WORLD_ID", "fictional-nba-world-1"
                ),
                os.environ.get(
                    "BASKETBALL_SIM_SEASON_ID", "fictional-nba-2026-27"
                ),
            ),
        )
        rows = cursor.fetchall()
    grouped: dict[str, tuple[str, list[PlayerProfile], list[str]]] = {}
    for (
        team_id, team_name, player_id, player_name, raw_profile, starter,
        availability, two_way, _order,
    ) in rows:
        if team_id not in grouped:
            grouped[team_id] = (team_name, [], [])
        profile = raw_profile if isinstance(raw_profile, dict) else json.loads(raw_profile)
        profile.update({
            "id": str(player_id),
            "name": str(player_name),
            "available": str(availability).casefold() not in {
                "out", "inactive", "suspended",
            },
            "two_way": bool(two_way),
        })
        grouped[team_id][1].append(PlayerProfile(**profile))
        if starter:
            grouped[team_id][2].append(str(player_id))
    teams: list[TeamProfile] = []
    for team_id, (team_name, players, starter_ids) in sorted(grouped.items()):
        if len(starter_ids) != 5:
            raise RuntimeError(f"Team {team_id} has {len(starter_ids)} configured starters")
        if len(players) < 5:
            raise RuntimeError(f"Team {team_id} has fewer than five rostered players")
        teams.append(TeamProfile(
            id=team_id,
            display_name=team_name,
            players=tuple(players),
            starting_five_ids=tuple(starter_ids),
            three_point_tendency=round(
                statistics.fmean(player.three_point_shooting for player in players)
            ),
        ))
    if len(teams) != 30:
        raise RuntimeError(f"Expected 30 runtime teams, found {len(teams)}")
    return teams


def _simulate(
    teams: list[TeamProfile],
    seeds: list[int],
    tuning: SpatialTuning,
) -> tuple[dict[str, list[float]], dict[str, int]]:
    values: dict[str, list[float]] = {}
    behavior: Counter[str] = Counter()
    teams_by_id = {team.id: team for team in teams}
    for seed in seeds:
        selector = random.Random(seed ^ 0x9E3779B97F4A7C15)
        home_id = selector.choice(sorted(teams_by_id))
        away_id = selector.choice([
            team_id for team_id in sorted(teams_by_id) if team_id != home_id
        ])
        home, away = teams_by_id[home_id], teams_by_id[away_id]
        result = simulate_spatial_game(
            MatchInputs(
                match_id=f"calibration-{seed}",
                home=home,
                away=away,
                seed=seed,
            ),
            tuning=tuning,
        )
        by_team: dict[str, list[Any]] = {home_id: [], away_id: []}
        for line in result.player_box_scores:
            by_team[line.team_id].append(line)
        possessions = Counter(
            event.team_id for event in result.events
            if event.event_type == EventType.POSSESSION_STARTED and event.team_id
        )
        team_points = {home_id: result.home_points, away_id: result.away_points}
        event_counts = Counter(event.event_type for event in result.events)
        behavior["games"] += 1
        behavior["screen_set"] += event_counts[EventType.SCREEN_SET]
        behavior["drive_started"] += event_counts[EventType.DRIVE_STARTED]
        behavior["passes_attempted"] += event_counts[EventType.PASS_ATTEMPTED]
        behavior["passes_completed"] += event_counts[EventType.PASS_COMPLETED]
        behavior["passes_intercepted"] += event_counts[EventType.PASS_INTERCEPTED]
        behavior["shots_contested"] += event_counts[EventType.SHOT_CONTESTED]
        behavior["rebounds"] += event_counts[EventType.REBOUND]

        for team_id in (home_id, away_id):
            lines = by_team[team_id]
            fga = sum(line.field_goals_attempted for line in lines)
            fgm = sum(line.field_goals_made for line in lines)
            three_pa = sum(line.three_pointers_attempted for line in lines)
            three_pm = sum(line.three_pointers_made for line in lines)
            two_pa = fga - three_pa
            two_pm = fgm - three_pm
            fta = sum(line.free_throws_attempted for line in lines)
            ftm = sum(line.free_throws_made for line in lines)
            rebounds_by_type = Counter(
                dict(event.details).get("rebound_type")
                for event in result.events
                if event.event_type == EventType.REBOUND
                and event.team_id == team_id
            )
            stats = {
                "points": float(team_points[team_id]),
                "possessions": float(possessions[team_id]),
                "offensive_rating": (
                    team_points[team_id] / possessions[team_id] * 100
                    if possessions[team_id] else 0.0
                ),
                "field_goal_attempts": float(fga),
                "field_goal_pct": _ratio(float(fgm), float(fga)),
                "two_point_attempts": float(two_pa),
                "two_point_pct": _ratio(float(two_pm), float(two_pa)),
                "three_point_attempts": float(three_pa),
                "three_point_pct": _ratio(float(three_pm), float(three_pa)),
                "free_throw_attempts": float(fta),
                "free_throw_pct": _ratio(float(ftm), float(fta)),
                "turnovers": float(sum(line.turnovers for line in lines)),
                "offensive_rebounds": float(rebounds_by_type["offensive"]),
                "defensive_rebounds": float(rebounds_by_type["defensive"]),
                "rebounds": float(sum(line.rebounds for line in lines)),
                "assists": float(sum(line.assists for line in lines)),
                "fouls": float(sum(line.personal_fouls for line in lines)),
            }
            for name, value in stats.items():
                if value is not None:
                    values.setdefault(name, []).append(float(value))
            for line in lines:
                if line.minutes_seconds <= 0:
                    continue
                player_possessions = (
                    line.field_goals_attempted
                    + 0.44 * line.free_throws_attempted
                    + line.turnovers
                )
                values.setdefault("player_points", []).append(float(line.points))
                values.setdefault("player_minutes", []).append(
                    line.minutes_seconds / 60
                )
                values.setdefault("player_usage", []).append(
                    player_possessions / possessions[team_id]
                    if possessions[team_id] else 0.0
                )
                values.setdefault("player_rebounds", []).append(float(line.rebounds))
                values.setdefault("player_assists", []).append(float(line.assists))
    return values, dict(behavior)


def _fit_score(
    simulated: dict[str, list[float]],
    historical: dict[str, list[float]],
) -> float:
    errors: list[float] = []
    for metric in FIT_METRICS:
        actual = _summary(historical.get(metric, []))
        observed = _summary(simulated.get(metric, []))
        if (
            actual["mean"] is None
            or observed["mean"] is None
            or actual["stddev"] is None
            or observed["stddev"] is None
        ):
            continue
        scale = max(float(actual["stddev"] or 0.0), 0.1)
        mean_error = (float(observed["mean"]) - float(actual["mean"])) / scale
        variation_error = (
            float(observed["stddev"]) - float(actual["stddev"])
        ) / scale
        quantile_errors: list[float] = []
        for quantile in ("q10", "q50", "q90"):
            actual_value = actual[quantile]
            observed_value = observed[quantile]
            if isinstance(actual_value, (int, float)) and isinstance(
                observed_value, (int, float)
            ):
                quantile_errors.append(
                    (float(observed_value) - float(actual_value)) / scale
                )
        if not quantile_errors:
            continue
        quantile_error = statistics.fmean(quantile_errors)
        errors.append(
            mean_error * mean_error
            + variation_error * variation_error
            + quantile_error * quantile_error
        )
    if not errors:
        raise RuntimeError("No matching historical metrics available for calibration")
    return statistics.fmean(errors)


def _comparisons(
    historical: dict[str, list[float]],
    simulated: dict[str, list[float]],
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for metric in sorted(set(historical) | set(simulated)):
        actual = _summary(historical.get(metric, []))
        observed = _summary(simulated.get(metric, []))
        actual_mean, sim_mean = actual["mean"], observed["mean"]
        historical_stddev = float(actual["stddev"] or 0.0)
        delta = (
            float(sim_mean) - float(actual_mean)
            if sim_mean is not None and actual_mean is not None
            else None
        )
        result[metric] = {
            "historical": actual,
            "simulated": observed,
            "mean_delta_simulated_minus_historical": delta,
            "standardized_mean_error": (
                delta / historical_stddev
                if delta is not None and historical_stddev > 0
                else None
            ),
        }
    return result


def run_calibration(
    *,
    training_games_per_candidate: int = 24,
    validation_games: int = 120,
) -> dict[str, Any]:
    if training_games_per_candidate < 1 or validation_games < 1:
        raise ValueError("calibration sample counts must be positive")
    started = time.perf_counter()
    cpu_started = resource.getrusage(resource.RUSAGE_SELF)
    training_team_games, training_players, training_coverage = _historical_data(
        TRAIN_SEASONS
    )
    validation_team_games, validation_players, validation_coverage = _historical_data(
        VALIDATION_SEASONS
    )
    training_metrics = _historical_metrics(training_team_games, training_players)
    validation_metrics = _historical_metrics(validation_team_games, validation_players)
    teams = _load_runtime_teams()

    training_seeds = list(range(2026120800, 2026120800 + training_games_per_candidate))
    candidates = [
        SpatialTuning(offset, tendency)
        for offset in (-0.05, 0.0, 0.05)
        for tendency in (0.75, 1.0, 1.25)
    ]
    fit_results: list[dict[str, Any]] = []
    for tuning in candidates:
        values, _ = _simulate(teams, training_seeds, tuning)
        score = _fit_score(values, training_metrics)
        fit_results.append({
            "parameters": asdict(tuning),
            "training_objective": score,
            "training_comparisons": _comparisons(training_metrics, values),
        })
    fit_results.sort(key=lambda result: result["training_objective"])
    selected_raw = fit_results[0]["parameters"]
    selected = SpatialTuning(**selected_raw)

    validation_seeds = list(range(202612081000, 202612081000 + validation_games))
    baseline_values, baseline_behavior = _simulate(
        teams, validation_seeds, SpatialTuning()
    )
    calibrated_values, calibrated_behavior = _simulate(
        teams, validation_seeds, selected
    )

    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            """
            WITH latest AS (
                SELECT player_id,team_id,two_way
                FROM nba_rosters_daily
                WHERE season=2027 AND as_of_date=(
                    SELECT max(as_of_date) FROM nba_rosters_daily WHERE season=2027
                )
            )
            SELECT
                count(*),
                count(*) FILTER (WHERE p.profile IS NOT NULL),
                count(*) FILTER (WHERE p.sample_size>0),
                count(*) FILTER (WHERE p.sample_size=0),
                count(*) FILTER (WHERE p.profile ?& ARRAY[
                    $$rim_shooting$$,$$midrange_shooting$$,
                    $$three_point_shooting$$,$$free_throw_shooting$$,
                    $$ball_handling$$,$$passing$$,$$defense$$,
                    $$usage$$,$$speed$$,$$acceleration$$
                ]),
                count(*) FILTER (WHERE latest.two_way),
                count(DISTINCT latest.team_id)
            FROM latest
            LEFT JOIN nba_player_profiles p USING(player_id)
            """
        )
        profile_coverage = cursor.fetchone()
    if profile_coverage is None:
        raise RuntimeError("Could not read current roster profile coverage")
    elapsed = time.perf_counter() - started
    cpu_finished = resource.getrusage(resource.RUSAGE_SELF)

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "engine_version": ENGINE_VERSION,
        "training_split": {
            "seasons": list(TRAIN_SEASONS),
            "historical_team_games": len(training_team_games),
            "historical_player_games": len(training_players),
            "coverage": training_coverage,
            "candidate_seeds": training_seeds,
            "games_per_candidate": len(training_seeds),
            "fitted_candidates": fit_results,
        },
        "validation_split": {
            "seasons": list(VALIDATION_SEASONS),
            "historical_team_games": len(validation_team_games),
            "historical_player_games": len(validation_players),
            "coverage": validation_coverage,
            "seeds": validation_seeds,
            "simulation_team_games_per_model": validation_games * 2,
            "baseline": _comparisons(validation_metrics, baseline_values),
            "calibrated": _comparisons(validation_metrics, calibrated_values),
            "selected_parameters": asdict(selected),
        },
        "player_profile_coverage": {
            "latest_roster_memberships": int(profile_coverage[0]),
            "with_profile": int(profile_coverage[1]),
            "with_observed_stat_sample": int(profile_coverage[2]),
            "without_observed_stat_sample": int(profile_coverage[3]),
            "with_required_simulation_attributes": int(profile_coverage[4]),
            "two_way_memberships": int(profile_coverage[5]),
            "teams": int(profile_coverage[6]),
        },
        "validation_engine_behavior": {
            "baseline": baseline_behavior,
            "calibrated": calibrated_behavior,
            "calibrated_screen_sets_per_game": (
                calibrated_behavior["screen_set"] / validation_games
            ),
            "calibrated_drives_per_game": (
                calibrated_behavior["drive_started"] / validation_games
            ),
            "calibrated_pass_completion_rate": (
                calibrated_behavior["passes_completed"]
                / max(1, calibrated_behavior["passes_attempted"])
            ),
            "calibrated_interceptions_per_game": (
                calibrated_behavior["passes_intercepted"] / validation_games
            ),
            "calibrated_contested_shots_per_game": (
                calibrated_behavior["shots_contested"] / validation_games
            ),
        },
        "resource_measurement": {
            "wall_seconds": elapsed,
            "process_max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "user_cpu_seconds": cpu_finished.ru_utime - cpu_started.ru_utime,
            "system_cpu_seconds": cpu_finished.ru_stime - cpu_started.ru_stime,
        },
        "limitations": [
            "Historical box scores are reconstructed from imported player game logs.",
            "Possessions use FGA + 0.44*FTA - OREB + turnovers.",
            "Current rosters and profiles are simulated; historical rosters are not reconstructed.",
            "The model has no ball-tracking coordinates; court geometry is generated.",
            "Train/validation scores do not establish NBA accuracy or causal player ratings.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-games-per-candidate", type=int, default=24)
    parser.add_argument("--validation-games", type=int, default=120)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = run_calibration(
        training_games_per_candidate=args.training_games_per_candidate,
        validation_games=args.validation_games,
    )
    encoded = json.dumps(report, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(f"{encoded}\n", encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
