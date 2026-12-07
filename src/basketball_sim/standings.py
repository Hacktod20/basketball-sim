"""Standings aggregation from completed simulated game results."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CompletedGameResult:
    fixture_id: str
    home_team_id: str
    away_team_id: str
    home_points: int
    away_points: int

    def __post_init__(self) -> None:
        if not self.fixture_id:
            raise ValueError("fixture_id must not be blank")
        if not self.home_team_id or not self.away_team_id:
            raise ValueError("team ids must not be blank")
        if self.home_team_id == self.away_team_id:
            raise ValueError("home and away teams must differ")
        if self.home_points < 0 or self.away_points < 0:
            raise ValueError("scores must be nonnegative")
        if self.home_points == self.away_points:
            raise ValueError("completed NBA games cannot end tied")


@dataclass(frozen=True, slots=True)
class TeamRecord:
    team_id: str
    wins: int = 0
    losses: int = 0
    points_for: int = 0
    points_against: int = 0

    @property
    def games_played(self) -> int:
        return self.wins + self.losses

    @property
    def point_differential(self) -> int:
        return self.points_for - self.points_against

    @property
    def win_percentage(self) -> float:
        if not self.games_played:
            return 0.0
        return self.wins / self.games_played


def calculate_records(
    team_ids: Iterable[str],
    results: Iterable[CompletedGameResult],
) -> dict[str, TeamRecord]:
    """Aggregate W/L and scoring; NBA tiebreakers/rank order are intentionally separate."""
    ids = tuple(team_ids)
    if len(ids) != len(set(ids)) or any(not team_id for team_id in ids):
        raise ValueError("team ids must be nonblank and unique")

    counters: dict[str, dict[str, int]] = {
        team_id: {"wins": 0, "losses": 0, "points_for": 0, "points_against": 0}
        for team_id in ids
    }
    seen_fixtures: set[str] = set()
    for result in results:
        if result.fixture_id in seen_fixtures:
            raise ValueError(f"duplicate completed result for fixture {result.fixture_id}")
        seen_fixtures.add(result.fixture_id)
        if result.home_team_id not in counters or result.away_team_id not in counters:
            raise ValueError(f"result {result.fixture_id} references an unknown team")

        home = counters[result.home_team_id]
        away = counters[result.away_team_id]
        home["points_for"] += result.home_points
        home["points_against"] += result.away_points
        away["points_for"] += result.away_points
        away["points_against"] += result.home_points
        if result.home_points > result.away_points:
            home["wins"] += 1
            away["losses"] += 1
        else:
            away["wins"] += 1
            home["losses"] += 1

    return {
        team_id: TeamRecord(team_id=team_id, **values)
        for team_id, values in counters.items()
    }
