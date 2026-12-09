"""Deterministic virtual regular-season fixtures, timestamps, and round assignment."""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from basketball_sim.league import Conference, Team

PROFILE_VERSION = "nba-82-generated-v1"


class ScheduleValidationError(ValueError):
    """Raised when league inputs or a generated schedule violate constraints."""


def _canonical_pair(left: str, right: str) -> tuple[str, str]:
    return (left, right) if left < right else (right, left)


@dataclass(frozen=True, slots=True)
class Fixture:
    id: str
    season_id: str
    home_team_id: str
    away_team_id: str
    game_date: date
    tipoff_utc: datetime
    venue_timezone: str
    round_number: int = 1
    stage: str = "regular_season"


@dataclass(frozen=True, slots=True)
class SeasonSchedule:
    season_id: str
    profile_version: str
    seed: str
    start_date: date
    end_date: date
    fixtures: tuple[Fixture, ...]
    max_games_per_day: int
    max_games_per_team_in_rolling_week: int


def generate_regular_season(
    teams: Iterable[Team],
    *,
    season_id: str,
    seed: str,
    start_date: date,
    end_date: date,
    max_games_per_day: int = 15,
    max_games_per_team_in_rolling_week: int = 4,
) -> SeasonSchedule:
    """Generate an 82-game opponent matrix with nominal audit dates and rounds.

    The opponent formula is the NBA-format baseline in the project research:
    four division games, 3 or 4 games against same-conference non-division
    opponents, and two games against each interconference opponent.
    """
    teams = tuple(teams)
    _validate_team_seed(teams)
    if not season_id.strip():
        raise ScheduleValidationError("season_id must not be blank")
    if not seed:
        raise ScheduleValidationError("seed must not be blank")
    if end_date < start_date:
        raise ScheduleValidationError("end_date must be on or after start_date")
    if max_games_per_day < 1:
        raise ScheduleValidationError("max_games_per_day must be positive")
    if max_games_per_team_in_rolling_week < 1:
        raise ScheduleValidationError("rolling-week limit must be positive")

    game_pairs = _generate_opponent_pairs(teams, seed)
    game_pairs.sort(
        key=lambda pair: _stable_key(
            seed,
            f"{pair[0]}|{pair[1]}|{pair[2]}",
        )
    )
    fixtures = _place_games(
        game_pairs,
        teams_by_id={team.id: team for team in teams},
        season_id=season_id,
        seed=seed,
        start_date=start_date,
        end_date=end_date,
        max_games_per_day=max_games_per_day,
        max_games_per_team_in_rolling_week=max_games_per_team_in_rolling_week,
    )
    schedule = SeasonSchedule(
        season_id=season_id,
        profile_version=PROFILE_VERSION,
        seed=seed,
        start_date=start_date,
        end_date=end_date,
        fixtures=tuple(fixtures),
        max_games_per_day=max_games_per_day,
        max_games_per_team_in_rolling_week=max_games_per_team_in_rolling_week,
    )
    round_numbers = _assign_rounds(schedule.fixtures, teams, seed)
    schedule = replace(
        schedule,
        fixtures=tuple(
            replace(fixture, round_number=round_numbers[fixture.id])
            for fixture in schedule.fixtures
        ),
    )
    validate_schedule(schedule, teams)
    return schedule


def validate_schedule(schedule: SeasonSchedule, teams: Iterable[Team]) -> None:
    """Validate schedule structure, opponent counts, home balance, and dates."""
    teams = tuple(teams)
    _validate_team_seed(teams)
    team_by_id = {team.id: team for team in teams}
    if len(schedule.fixtures) != 1230:
        raise ScheduleValidationError(
            f"NBA-format 82-game schedule must contain 1230 games, got {len(schedule.fixtures)}"
        )

    games_played: Counter[str] = Counter()
    home_games: Counter[str] = Counter()
    opponent_counts: Counter[tuple[str, str]] = Counter()
    home_pair_counts: Counter[tuple[str, str]] = Counter()
    date_teams: dict[date, set[str]] = defaultdict(set)
    date_game_counts: Counter[date] = Counter()
    team_dates: dict[str, list[date]] = defaultdict(list)
    seen_fixture_ids: set[str] = set()
    rounds: dict[int, list[Fixture]] = defaultdict(list)

    for fixture in schedule.fixtures:
        if fixture.id in seen_fixture_ids:
            raise ScheduleValidationError(f"duplicate fixture id: {fixture.id}")
        seen_fixture_ids.add(fixture.id)
        if fixture.round_number < 1:
            raise ScheduleValidationError(
                f"fixture {fixture.id} has invalid round {fixture.round_number}"
            )
        rounds[fixture.round_number].append(fixture)
        if fixture.season_id != schedule.season_id:
            raise ScheduleValidationError(f"fixture {fixture.id} belongs to another season")
        if fixture.home_team_id == fixture.away_team_id:
            raise ScheduleValidationError(f"fixture {fixture.id} has the same home and away team")
        if fixture.home_team_id not in team_by_id or fixture.away_team_id not in team_by_id:
            raise ScheduleValidationError(f"fixture {fixture.id} references an unknown team")
        if fixture.tipoff_utc.tzinfo is None or fixture.tipoff_utc.utcoffset() != timedelta(0):
            raise ScheduleValidationError(f"fixture {fixture.id} tipoff must be timezone-aware UTC")
        game_date = fixture.game_date
        if not schedule.start_date <= game_date <= schedule.end_date:
            raise ScheduleValidationError(f"fixture {fixture.id} is outside the season window")
        local_game_date = fixture.tipoff_utc.astimezone(
            ZoneInfo(fixture.venue_timezone)
        ).date()
        if local_game_date != game_date:
            raise ScheduleValidationError(f"fixture {fixture.id} local date does not match tip-off")
        if fixture.venue_timezone != team_by_id[fixture.home_team_id].venue_timezone:
            raise ScheduleValidationError(
                f"fixture {fixture.id} venue timezone does not match home team"
            )

        home, away = fixture.home_team_id, fixture.away_team_id
        games_played[home] += 1
        games_played[away] += 1
        home_games[home] += 1
        pair = _canonical_pair(home, away)
        opponent_counts[pair] += 1
        home_pair_counts[(home, away)] += 1
        date_game_counts[game_date] += 1
        for team_id in (home, away):
            if team_id in date_teams[game_date]:
                raise ScheduleValidationError(
                    f"team {team_id} has overlapping games on {game_date}"
                )
            date_teams[game_date].add(team_id)
            team_dates[team_id].append(game_date)

    if any(count != 82 for count in games_played.values()):
        raise ScheduleValidationError("every team must have exactly 82 regular-season games")
    if set(rounds) != set(range(1, 83)):
        raise ScheduleValidationError("regular season must contain 82 consecutive rounds")
    for round_number, round_fixtures in rounds.items():
        if len(round_fixtures) != 15:
            raise ScheduleValidationError(
                f"round {round_number} must contain exactly 15 fixtures"
            )
        teams_in_round = [
            team_id
            for fixture in round_fixtures
            for team_id in (fixture.home_team_id, fixture.away_team_id)
        ]
        if len(set(teams_in_round)) != 30 or set(teams_in_round) != set(team_by_id):
            raise ScheduleValidationError(
                f"round {round_number} must schedule each team exactly once"
            )
    if any(home_games[team.id] != 41 for team in teams):
        raise ScheduleValidationError("every team must have exactly 41 home games")
    if any(count > schedule.max_games_per_day for count in date_game_counts.values()):
        raise ScheduleValidationError("daily league game limit exceeded")
    if any(
        count > schedule.max_games_per_team_in_rolling_week
        for games in team_dates.values()
        for count in _rolling_seven_day_counts(games)
    ):
        raise ScheduleValidationError("team rolling-week game limit exceeded")

    for left in teams:
        for right in teams:
            if left.id >= right.id:
                continue
            actual = opponent_counts[_canonical_pair(left.id, right.id)]
            if left.conference != right.conference:
                expected = 2
            elif left.division == right.division:
                expected = 4
            else:
                expected = actual
                if expected not in (3, 4):
                    raise ScheduleValidationError(
                        f"same-conference opponents {left.id}/{right.id} must play 3 or 4 games"
                    )
            if actual != expected:
                raise ScheduleValidationError(
                    f"opponents {left.id}/{right.id} play {actual}, expected {expected}"
                )
            expected_home_games = actual // 2
            left_home = home_pair_counts[(left.id, right.id)]
            right_home = home_pair_counts[(right.id, left.id)]
            if left_home != expected_home_games or right_home != expected_home_games:
                if actual == 3 and sorted((left_home, right_home)) == [1, 2]:
                    continue
                raise ScheduleValidationError(
                    f"opponents {left.id}/{right.id} have unbalanced home fixtures"
                )

    for team in teams:
        intra_division_four = sum(
            (
                other.id != team.id
                and other.conference == team.conference
                and other.division != team.division
                and opponent_counts[_canonical_pair(team.id, other.id)] == 4
            )
            for other in teams
        )
        intra_division_three = sum(
            (
                other.id != team.id
                and other.conference == team.conference
                and other.division != team.division
                and opponent_counts[_canonical_pair(team.id, other.id)] == 3
            )
            for other in teams
        )
        if (intra_division_four, intra_division_three) != (6, 4):
            raise ScheduleValidationError(
                f"team {team.id} must play six conference opponents 4 times "
                "and four opponents 3 times"
            )


def _assign_rounds(
    fixtures: tuple[Fixture, ...],
    teams: tuple[Team, ...],
    seed: str,
) -> dict[str, int]:
    team_ids = sorted(team.id for team in teams)
    team_indexes = {team_id: index for index, team_id in enumerate(team_ids)}
    fixtures_by_pair: dict[tuple[int, int], list[str]] = defaultdict(list)

    for fixture in fixtures:
        home_index = team_indexes[fixture.home_team_id]
        away_index = team_indexes[fixture.away_team_id]
        pair = (
            (home_index, away_index)
            if home_index < away_index
            else (away_index, home_index)
        )
        fixtures_by_pair[pair].append(fixture.id)

    for attempt in range(64):
        remaining = Counter({
            pair: len(fixture_ids) for pair, fixture_ids in fixtures_by_pair.items()
        })
        fixture_ids_by_pair = {
            pair: fixture_ids.copy() for pair, fixture_ids in fixtures_by_pair.items()
        }
        round_numbers: dict[str, int] = {}
        for round_number in range(1, 83):
            edge_order = sorted(
                remaining,
                key=lambda pair: _stable_key(
                    seed,
                    f"rounds|{attempt}|{round_number}|{pair}",
                ),
            )
            vertex_order = sorted(
                range(len(team_ids)),
                key=lambda vertex: _stable_key(
                    seed,
                    f"rounds|{attempt}|{round_number}|{team_ids[vertex]}",
                ),
            )
            matching = _maximum_matching(
                len(team_ids),
                edge_order,
                vertex_order=vertex_order,
            )
            if len(matching) != 15:
                break
            for pair in matching:
                fixture_id = fixture_ids_by_pair[pair].pop()
                round_numbers[fixture_id] = round_number
                remaining[pair] -= 1
                if remaining[pair] == 0:
                    del remaining[pair]
        if not remaining and len(round_numbers) == len(fixtures):
            return round_numbers

    raise ScheduleValidationError(
        "could not decompose the regular-season schedule into complete rounds"
    )


def _maximum_matching(
    vertex_count: int,
    edges: list[tuple[int, int]],
    *,
    vertex_order: list[int],
) -> list[tuple[int, int]]:
    graph: list[list[int]] = [[] for _ in range(vertex_count)]
    for left, right in edges:
        graph[left].append(right)
        graph[right].append(left)

    match = [-1] * vertex_count
    parent = [-1] * vertex_count
    base = list(range(vertex_count))
    used = [False] * vertex_count
    blossom = [False] * vertex_count

    def least_common_ancestor(left: int, right: int) -> int:
        path = [False] * vertex_count
        while True:
            left = base[left]
            path[left] = True
            if match[left] == -1:
                break
            left = parent[match[left]]
        while True:
            right = base[right]
            if path[right]:
                return right
            right = parent[match[right]]

    def mark_path(vertex: int, root: int, child: int) -> None:
        while base[vertex] != root:
            blossom[base[vertex]] = True
            blossom[base[match[vertex]]] = True
            parent[vertex] = child
            child = match[vertex]
            vertex = parent[match[vertex]]

    def find_augmenting_path(root: int) -> bool:
        nonlocal base, blossom, parent, used
        used = [False] * vertex_count
        parent = [-1] * vertex_count
        base = list(range(vertex_count))
        queue = [root]
        used[root] = True
        queue_index = 0

        while queue_index < len(queue):
            vertex = queue[queue_index]
            queue_index += 1
            for neighbor in graph[vertex]:
                if base[vertex] == base[neighbor] or match[vertex] == neighbor:
                    continue
                if (
                    neighbor == root
                    or (match[neighbor] != -1 and parent[match[neighbor]] != -1)
                ):
                    common_base = least_common_ancestor(vertex, neighbor)
                    blossom = [False] * vertex_count
                    mark_path(vertex, common_base, neighbor)
                    mark_path(neighbor, common_base, vertex)
                    for index in range(vertex_count):
                        if blossom[base[index]]:
                            base[index] = common_base
                            if not used[index]:
                                used[index] = True
                                queue.append(index)
                elif parent[neighbor] == -1:
                    parent[neighbor] = vertex
                    if match[neighbor] == -1:
                        current = neighbor
                        while current != -1:
                            previous = parent[current]
                            next_vertex = match[previous] if previous != -1 else -1
                            match[current] = previous
                            if previous != -1:
                                match[previous] = current
                            current = next_vertex
                        return True
                    matched_vertex = match[neighbor]
                    used[matched_vertex] = True
                    queue.append(matched_vertex)
        return False

    for vertex in vertex_order:
        if match[vertex] == -1:
            find_augmenting_path(vertex)

    return [
        (vertex, match[vertex])
        for vertex in range(vertex_count)
        if vertex < match[vertex]
    ]


def _validate_team_seed(teams: tuple[Team, ...]) -> None:
    if len(teams) != 30:
        raise ScheduleValidationError(f"expected 30 teams, got {len(teams)}")
    if len({team.id for team in teams}) != len(teams):
        raise ScheduleValidationError("team ids must be unique")
    for conference in Conference:
        members = [team for team in teams if team.conference == conference]
        if len(members) != 15:
            raise ScheduleValidationError(f"{conference.value} conference must contain 15 teams")
        divisions: dict[str, int] = Counter(team.division for team in members)
        if len(divisions) != 3 or any(count != 5 for count in divisions.values()):
            raise ScheduleValidationError(
                f"{conference.value} conference must contain three divisions of five teams"
            )


def _generate_opponent_pairs(teams: tuple[Team, ...], seed: str) -> list[tuple[str, str, int]]:
    counts: Counter[tuple[str, str]] = Counter()
    by_id = {team.id: team for team in teams}

    def add_pair(left: Team, right: Team, games: int) -> None:
        counts[_canonical_pair(left.id, right.id)] = games

    for index, left in enumerate(teams):
        for right in teams[index + 1 :]:
            if left.conference != right.conference:
                add_pair(left, right, 2)
            elif left.division == right.division:
                add_pair(left, right, 4)
            else:
                add_pair(left, right, 3)

    for conference in Conference:
        divisions = sorted({team.division for team in teams if team.conference == conference})
        ordered_members: dict[str, list[Team]] = {}
        for division in divisions:
            members = [
                team
                for team in teams
                if team.conference == conference and team.division == division
            ]
            ordered_members[division] = sorted(
                members,
                key=lambda team: _stable_key(seed, f"extra-game-order|{team.id}"),
            )

        for division_index, division in enumerate(divisions):
            next_division = divisions[(division_index + 1) % len(divisions)]
            left_members = ordered_members[division]
            right_members = ordered_members[next_division]
            for left_index, left in enumerate(left_members):
                for offset in (0, 1, 2):
                    right = right_members[(left_index + offset) % 5]
                    pair = _canonical_pair(left.id, right.id)
                    counts[pair] += 1

    if any(team_id not in by_id for pair in counts for team_id in pair):
        raise ScheduleValidationError("generated opponent matrix references an unknown team")

    three_game_edges = [pair for pair, count in counts.items() if count == 3]
    orientation = _balanced_orientation(three_game_edges, seed)
    games: list[tuple[str, str, int]] = []
    for pair, count in sorted(counts.items()):
        left_id, right_id = pair
        if count == 4:
            games.extend(
                [
                    (left_id, right_id, 1),
                    (right_id, left_id, 2),
                    (left_id, right_id, 3),
                    (right_id, left_id, 4),
                ]
            )
        elif count == 2:
            games.extend([(left_id, right_id, 1), (right_id, left_id, 2)])
        elif count == 3:
            home_team = orientation[pair]
            away_team = right_id if home_team == left_id else left_id
            games.extend([(home_team, away_team, 1), (home_team, away_team, 2)])
            games.append((away_team, home_team, 3))
        else:
            raise ScheduleValidationError(f"unsupported opponent count {count} for {pair}")
    return games


def _balanced_orientation(
    edges: list[tuple[str, str]],
    seed: str,
) -> dict[tuple[str, str], str]:
    """Orient an even-degree graph so each vertex has equal in/out degree."""
    adjacency: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for edge_index, (left, right) in enumerate(edges):
        adjacency[left].append((right, edge_index))
        adjacency[right].append((left, edge_index))

    for node, neighbors in adjacency.items():
        neighbors.sort(key=lambda item: _stable_key(seed, f"orientation|{node}|{item[0]}"))

    unused = set(range(len(edges)))
    orientation: dict[tuple[str, str], str] = {}
    for start in sorted(adjacency, key=lambda node: _stable_key(seed, f"start|{node}")):
        while any(edge_index in unused for _, edge_index in adjacency[start]):
            stack = [start]
            circuit: list[str] = []
            while stack:
                node = stack[-1]
                available = next(
                    (neighbor for neighbor in adjacency[node] if neighbor[1] in unused),
                    None,
                )
                if available is None:
                    circuit.append(stack.pop())
                    continue
                neighbor, edge_index = available
                unused.remove(edge_index)
                stack.append(neighbor)
            circuit.reverse()
            for left, right in zip(circuit, circuit[1:], strict=False):
                orientation[_canonical_pair(left, right)] = left

    if unused or len(orientation) != len(edges):
        raise ScheduleValidationError("could not orient the three-game opponent graph")
    return orientation


def _place_games(
    games: list[tuple[str, str, int]],
    *,
    teams_by_id: dict[str, Team],
    season_id: str,
    seed: str,
    start_date: date,
    end_date: date,
    max_games_per_day: int,
    max_games_per_team_in_rolling_week: int,
) -> list[Fixture]:
    dates: list[date] = []
    current = start_date
    while current <= end_date:
        dates.append(current)
        current += timedelta(days=1)
    if not dates:
        raise ScheduleValidationError("season window contains no dates")

    games_on_date: Counter[date] = Counter()
    teams_on_date: dict[date, set[str]] = defaultdict(set)
    team_dates: dict[str, Counter[date]] = defaultdict(Counter)
    fixtures: list[Fixture] = []
    total_games = len(games)

    for index, (home_id, away_id, meeting_number) in enumerate(games):
        target_index = round(index * (len(dates) - 1) / max(total_games - 1, 1))
        candidates: list[tuple[tuple[int, int, str], date]] = []
        for candidate_index, game_date in enumerate(dates):
            if games_on_date[game_date] >= max_games_per_day:
                continue
            if home_id in teams_on_date[game_date] or away_id in teams_on_date[game_date]:
                continue
            if not _can_schedule_in_rolling_week(
                game_date, team_dates[home_id], max_games_per_team_in_rolling_week
            ):
                continue
            if not _can_schedule_in_rolling_week(
                game_date, team_dates[away_id], max_games_per_team_in_rolling_week
            ):
                continue
            key = (
                abs(candidate_index - target_index),
                games_on_date[game_date],
                _stable_key(seed, f"date|{home_id}|{away_id}|{meeting_number}|{game_date}"),
            )
            candidates.append((key, game_date))
        if not candidates:
            raise ScheduleValidationError(
                f"season window cannot fit all games under the configured calendar constraints; "
                f"failed to place {home_id} vs {away_id}"
            )

        _, game_date = min(candidates, key=lambda item: item[0])
        home_team = teams_by_id[home_id]
        try:
            venue_zone = ZoneInfo(home_team.venue_timezone)
        except ZoneInfoNotFoundError as error:
            raise ScheduleValidationError(
                f"unknown venue timezone for {home_id}: {home_team.venue_timezone}"
            ) from error
        local_time = _choose_tipoff_time(game_date, seed, home_id, away_id, meeting_number)
        tipoff_utc = datetime.combine(game_date, local_time, tzinfo=venue_zone).astimezone(UTC)
        fixture_id = hashlib.sha256(
            f"{season_id}|{seed}|{home_id}|{away_id}|{meeting_number}".encode()
        ).hexdigest()[:32]
        fixtures.append(
            Fixture(
                id=fixture_id,
                season_id=season_id,
                home_team_id=home_id,
                away_team_id=away_id,
                game_date=game_date,
                tipoff_utc=tipoff_utc,
                venue_timezone=home_team.venue_timezone,
            )
        )
        games_on_date[game_date] += 1
        teams_on_date[game_date].update((home_id, away_id))
        team_dates[home_id][game_date] += 1
        team_dates[away_id][game_date] += 1

    return sorted(fixtures, key=lambda fixture: (fixture.tipoff_utc, fixture.id))


def _choose_tipoff_time(
    game_date: date,
    seed: str,
    home_id: str,
    away_id: str,
    meeting: int,
) -> time:
    weekday_times = (time(19, 0), time(19, 30), time(20, 0))
    weekend_times = (time(13, 0), time(15, 30), time(18, 0), time(19, 30))
    choices = weekend_times if game_date.weekday() >= 5 else weekday_times
    position = int(_stable_key(seed, f"tipoff|{home_id}|{away_id}|{meeting}"), 16) % len(choices)
    return choices[position]


def _can_schedule_in_rolling_week(game_date: date, previous: Counter[date], limit: int) -> bool:
    for offset in range(-6, 1):
        window_start = game_date + timedelta(days=offset)
        games_in_window = sum(
            previous.get(window_start + timedelta(days=day_offset), 0)
            for day_offset in range(7)
        )
        if games_in_window + 1 > limit:
            return False
    return True


def _rolling_seven_day_counts(games: list[date]) -> list[int]:
    ordered = sorted(games)
    return [
        sum(1 for candidate in ordered if 0 <= (game_date - candidate).days < 7)
        for game_date in ordered
    ]


def _stable_key(seed: str, value: str) -> str:
    return hashlib.sha256(f"{seed}|{value}".encode()).hexdigest()
