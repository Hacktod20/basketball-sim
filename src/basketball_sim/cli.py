"""Command-line entry points for local engine experiments."""

from __future__ import annotations

import argparse
from time import perf_counter

from basketball_sim.data.fictional_seed import fictional_exhibition_inputs
from basketball_sim.domain.match import EventType, MatchResult, simulate_game
from basketball_sim.domain.spatial import simulate_spatial_game


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a fictional Basketball Sim exhibition.")
    parser.add_argument("--seed", type=int, default=20261207, help="deterministic match seed")
    parser.add_argument("--games", type=int, default=1, help="number of seeded games to run")
    parser.add_argument(
        "--engine",
        choices=("spatial", "baseline"),
        default="spatial",
        help="spatial runtime engine or previous possession prototype",
    )
    args = parser.parse_args()
    if args.games < 1:
        parser.error("--games must be positive")

    simulate = simulate_spatial_game if args.engine == "spatial" else simulate_game
    started_at = perf_counter()
    results = [
        simulate(fictional_exhibition_inputs(args.seed + game_number))
        for game_number in range(args.games)
    ]
    elapsed_seconds = perf_counter() - started_at
    if len(results) == 1:
        _print_result(results[0])
    else:
        print(
            f"batch games={len(results)} elapsed_seconds={elapsed_seconds:.3f} "
            f"games_per_second={len(results) / elapsed_seconds:.1f} "
            f"mean_home_points={sum(game.home_points for game in results) / len(results):.1f} "
            f"mean_away_points={sum(game.away_points for game in results) / len(results):.1f} "
            f"mean_events={sum(len(game.events) for game in results) / len(results):.1f}"
        )


def _print_result(result: MatchResult) -> None:
    home_name = result.home_team_id
    away_name = result.away_team_id
    team_names = {
        "harbor-city": "Harbor City Comets",
        "north-valley": "North Valley Owls",
    }
    home_name = team_names.get(home_name, home_name)
    away_name = team_names.get(away_name, away_name)
    made_shots = sum(event.event_type == EventType.SHOT_MADE for event in result.events)
    made_free_throws = sum(event.event_type == EventType.FREE_THROW_MADE for event in result.events)
    turnovers = sum(event.event_type == EventType.TURNOVER for event in result.events)
    print(
        f"{result.match_id}: {home_name} {result.home_points}, "
        f"{away_name} {result.away_points} "
        f"({result.periods_played} periods; {len(result.events)} events; "
        f"{made_shots} made field goals; {made_free_throws} made free throws; "
        f"{turnovers} turnovers)"
    )
    for line in result.player_box_scores:
        if line.points:
            print(
                f"  {line.player_id}: {line.points} PTS, "
                f"{line.field_goals_made}/{line.field_goals_attempted} FG, "
                f"{line.three_pointers_made}/{line.three_pointers_attempted} 3P, "
                f"{line.free_throws_made}/{line.free_throws_attempted} FT, "
                f"{line.rebounds} REB, {line.assists} AST, "
                f"{line.minutes_seconds // 60} MIN"
            )


if __name__ == "__main__":
    main()
