import json
from collections import defaultdict
from dataclasses import replace

import pytest

from basketball_sim.data.fictional_seed import fictional_exhibition_inputs
from basketball_sim.domain.match import (
    EventType,
    MatchInputs,
    MatchSession,
    TeamProfile,
    simulate_game,
)


def test_same_seed_replays_the_same_events_and_box_score():
    inputs = fictional_exhibition_inputs(7919)

    assert simulate_game(inputs) == simulate_game(inputs)


def test_incremental_session_checkpoint_resumes_exactly():
    inputs = fictional_exhibition_inputs(7919)
    expected = simulate_game(inputs)
    session = MatchSession(inputs)
    progress = session.advance(7)
    assert progress.game_seconds_elapsed > 0
    emitted = list(progress.events)

    snapshot = json.loads(json.dumps(session.snapshot()))
    resumed = MatchSession(inputs, snapshot)
    while True:
        progress = resumed.advance(1)
        emitted.extend(progress.events)
        if progress.complete:
            break

    actual = resumed.result(expected.events)
    assert tuple(emitted) == expected.events
    assert actual.home_points == expected.home_points
    assert actual.away_points == expected.away_points
    assert actual.player_box_scores == expected.player_box_scores


def test_snapshot_checksum_rejects_modified_state():
    inputs = fictional_exhibition_inputs(8821)
    session = MatchSession(inputs)
    session.advance(1)
    snapshot = json.loads(json.dumps(session.snapshot()))
    snapshot["home_score"] += 1

    with pytest.raises(ValueError, match="checksum"):
        MatchSession(inputs, snapshot)


def test_score_and_player_box_score_reconcile_with_scoring_events():
    result = simulate_game(fictional_exhibition_inputs(42))
    player_points = defaultdict(int)
    scoring_event_points = defaultdict(int)

    for line in result.player_box_scores:
        assert line.points == (
            2 * line.field_goals_made
            + line.three_pointers_made
            + line.free_throws_made
        )
        assert line.three_pointers_made <= line.field_goals_made
        assert line.three_pointers_made <= line.three_pointers_attempted
        assert line.field_goals_made <= line.field_goals_attempted
        assert line.free_throws_made <= line.free_throws_attempted
        player_points[line.team_id] += line.points

    for event in result.events:
        if event.event_type in (EventType.SHOT_MADE, EventType.FREE_THROW_MADE):
            assert event.team_id is not None
            scoring_event_points[event.team_id] += event.points

    assert result.home_points == player_points[result.home_team_id]
    assert result.away_points == player_points[result.away_team_id]
    assert result.home_points == scoring_event_points[result.home_team_id]
    assert result.away_points == scoring_event_points[result.away_team_id]
    assert result.home_points != result.away_points


def test_events_are_ordered_and_attempts_match_box_score():
    result = simulate_game(fictional_exhibition_inputs(101))
    sequences = [event.sequence for event in result.events]
    event_ids = [event.event_id for event in result.events]
    attempted_shots = defaultdict(int)
    attempted_threes = defaultdict(int)
    assists = defaultdict(int)
    event_types = [event.event_type for event in result.events]

    for event in result.events:
        if event.event_type == EventType.SHOT_ATTEMPTED:
            assert event.player_id is not None
            attempted_shots[event.player_id] += 1
            if dict(event.details)["shot_value"] == 3:
                attempted_threes[event.player_id] += 1
        if event.event_type == EventType.ASSIST_RECORDED:
            assert event.player_id is not None
            assists[event.player_id] += 1

    assert sequences == list(range(1, len(result.events) + 1))
    assert len(event_ids) == len(set(event_ids))
    assert event_types[0] == EventType.GAME_STARTED
    assert event_types[-1] == EventType.GAME_FINAL
    for line in result.player_box_scores:
        assert line.field_goals_attempted == attempted_shots[line.player_id]
        assert line.three_pointers_attempted == attempted_threes[line.player_id]
        assert line.assists == assists[line.player_id]


def test_fatigue_triggers_substitutions_and_tracks_player_minutes():
    inputs = fictional_exhibition_inputs(212)
    teams = []
    for team in (inputs.home, inputs.away):
        players = tuple(
            replace(player, stamina=0 if player.id in team.starting_five_ids else 100)
            for player in team.players
        )
        teams.append(replace(team, players=players))
    inputs = replace(inputs, home=teams[0], away=teams[1])
    result = simulate_game(inputs)

    for team in (inputs.home, inputs.away):
        starters = set(team.starting_five_ids)
        substitutions = [
            event for event in result.events
            if event.event_type == EventType.SUBSTITUTION and event.team_id == team.id
        ]
        assert substitutions
        assert any(
            line.team_id == team.id and line.player_id not in starters
            and line.minutes_seconds > 0
            for line in result.player_box_scores
        )
        assert sum(
            line.minutes_seconds for line in result.player_box_scores
            if line.team_id == team.id
        ) == 5 * (
            4 * inputs.regulation_period_seconds
            + max(0, result.periods_played - 4) * inputs.overtime_period_seconds
        )
        for event in substitutions:
            assert dict(event.details)["reason"] == "fatigue"
            assert dict(event.details)["outgoing_player_id"] in {
                player.id for player in team.players
            }


def test_every_missed_field_goal_is_followed_by_a_rebound_event():
    result = simulate_game(fictional_exhibition_inputs(308))
    for index, event in enumerate(result.events):
        if event.event_type == EventType.SHOT_MISSED:
            assert result.events[index + 1].event_type == EventType.REBOUND


def test_team_requires_five_players_and_nonzero_usage():
    valid = fictional_exhibition_inputs(1).home
    with pytest.raises(ValueError, match="at least five players"):
        TeamProfile("invalid", "Invalid", valid.players[:4], valid.starting_five_ids[:4])

    zero_usage = tuple(replace(player, usage=0) for player in valid.players)
    with pytest.raises(ValueError, match="nonzero usage"):
        TeamProfile("invalid", "Invalid", zero_usage, valid.starting_five_ids)


def test_match_rejects_reused_player_identity_across_teams():
    inputs = fictional_exhibition_inputs(5)
    duplicate_player_away = TeamProfile(
        id=inputs.away.id,
        display_name=inputs.away.display_name,
        players=(inputs.home.players[0], *inputs.away.players[1:]),
        starting_five_ids=(
            inputs.home.players[0].id,
            *inputs.away.starting_five_ids[1:],
        ),
        three_point_tendency=inputs.away.three_point_tendency,
    )
    with pytest.raises(ValueError, match="unique across both teams"):
        MatchInputs(
            match_id="invalid",
            home=inputs.home,
            away=duplicate_player_away,
            seed=inputs.seed,
        )
