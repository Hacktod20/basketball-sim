from collections import Counter, defaultdict
from datetime import date
from functools import cache
from zoneinfo import ZoneInfo

from basketball_sim.league import nba_team_seed
from basketball_sim.schedule import generate_regular_season


@cache
def make_schedule(seed: str = "test-season"):
    return generate_regular_season(
        nba_team_seed(),
        season_id="test-2026",
        seed=seed,
        start_date=date(2026, 10, 1),
        end_date=date(2027, 4, 30),
    )


def test_generated_schedule_has_nba_format_opponent_and_home_balance():
    teams = nba_team_seed()
    schedule = make_schedule()
    played = Counter()
    home = Counter()
    opponents = Counter()
    home_opponents = Counter()
    for fixture in schedule.fixtures:
        played[fixture.home_team_id] += 1
        played[fixture.away_team_id] += 1
        home[fixture.home_team_id] += 1
        opponents[tuple(sorted((fixture.home_team_id, fixture.away_team_id)))] += 1
        home_opponents[(fixture.home_team_id, fixture.away_team_id)] += 1

    assert len(schedule.fixtures) == 1230
    assert set(played.values()) == {82}
    assert set(home[team.id] for team in teams) == {41}

    rounds: dict[int, list[str]] = defaultdict(list)
    for fixture in schedule.fixtures:
        rounds[fixture.round_number].extend(
            (fixture.home_team_id, fixture.away_team_id)
        )
    assert set(rounds) == set(range(1, 83))
    for team_ids in rounds.values():
        assert len(team_ids) == 30
        assert len(set(team_ids)) == 30

    for left in teams:
        same_conference_four = 0
        same_conference_three = 0
        for right in teams:
            if left.id == right.id:
                continue
            games = opponents[tuple(sorted((left.id, right.id)))]
            if left.conference != right.conference:
                assert games == 2
            elif left.division == right.division:
                assert games == 4
                assert home_opponents[(left.id, right.id)] == 2
                assert home_opponents[(right.id, left.id)] == 2
            elif games == 4:
                same_conference_four += 1
                assert home_opponents[(left.id, right.id)] == 2
                assert home_opponents[(right.id, left.id)] == 2
            else:
                assert games == 3
                same_conference_three += 1
                assert sorted(
                    [
                        home_opponents[(left.id, right.id)],
                        home_opponents[(right.id, left.id)],
                    ]
                ) == [1, 2]
        assert (same_conference_four, same_conference_three) == (6, 4)


def test_schedule_is_deterministic_for_same_seed_and_changes_with_seed():
    first = make_schedule("seed-a")
    second = make_schedule("seed-a")
    different = make_schedule("seed-b")
    assert first.fixtures == second.fixtures
    assert first.fixtures != different.fixtures


def test_calendar_has_no_doubleheaders_and_respects_rolling_week_limit():
    schedule = make_schedule()
    teams_by_date: dict[date, set[str]] = defaultdict(set)
    team_dates: dict[str, list[date]] = defaultdict(list)
    for fixture in schedule.fixtures:
        game_date = fixture.game_date
        for team_id in (fixture.home_team_id, fixture.away_team_id):
            assert team_id not in teams_by_date[game_date]
            teams_by_date[game_date].add(team_id)
            team_dates[team_id].append(game_date)

    assert max(len(team_ids) // 2 for team_ids in teams_by_date.values()) <= 15
    for dates in team_dates.values():
        for game_date in dates:
            assert sum(0 <= (game_date - other).days < 7 for other in dates) <= 4


def test_kickoff_is_utc_and_home_venue_timezone_is_retained():
    teams = {team.id: team for team in nba_team_seed()}
    for fixture in make_schedule().fixtures:
        assert fixture.tipoff_utc.utcoffset().total_seconds() == 0
        local_date = fixture.tipoff_utc.astimezone(ZoneInfo(fixture.venue_timezone)).date()
        assert local_date == fixture.game_date
        assert fixture.venue_timezone == teams[fixture.home_team_id].venue_timezone
