import json
from dataclasses import replace

from basketball_sim.data.fictional_seed import fictional_exhibition_inputs
from basketball_sim.domain.match import EventType
from basketball_sim.domain.spatial import (
    ENGINE_VERSION,
    SpatialMatchSession,
    SpatialTuning,
    simulate_spatial_game,
)


def test_spatial_session_moves_players_and_checkpoint_resumes_exactly():
    inputs = fictional_exhibition_inputs(7919)
    session = SpatialMatchSession(inputs)
    progress = session.advance()

    assert progress.game_seconds_elapsed > 0
    assert any(event.event_type == EventType.DRIVE_STARTED for event in progress.events)
    court = session.snapshot()["court_state"]
    assert isinstance(court, dict)
    positions = court["players"]
    assert isinstance(positions, dict)
    assert len({tuple(position[:2]) for position in positions.values()}) > 5

    checkpoint = json.loads(json.dumps(session.snapshot()))
    expected_next = session.advance()
    resumed = SpatialMatchSession(inputs, checkpoint)
    actual_next = resumed.advance()

    assert actual_next == expected_next
    assert resumed.snapshot()["engine_version"] == ENGINE_VERSION


def test_max_speed_profiles_produce_resumable_court_snapshots():
    inputs = fictional_exhibition_inputs(7919)
    home_players = tuple(
        replace(player, speed=100, acceleration=100)
        for player in inputs.home.players
    )
    away_players = tuple(
        replace(player, speed=100, acceleration=100)
        for player in inputs.away.players
    )
    inputs = replace(
        inputs,
        home=replace(inputs.home, players=home_players),
        away=replace(inputs.away, players=away_players),
    )
    session = SpatialMatchSession(inputs)
    session.advance()

    resumed = SpatialMatchSession(
        inputs,
        json.loads(json.dumps(session.snapshot())),
    )
    assert resumed.advance().event_sequence > 0


def test_tuned_parameters_are_saved_and_replayed_from_snapshot():
    inputs = fictional_exhibition_inputs(7919)
    tuning = SpatialTuning(
        shot_probability_offset=0.03,
        three_point_tendency_multiplier=1.2,
    )
    session = SpatialMatchSession(inputs, tuning=tuning)
    session.advance()
    checkpoint = json.loads(json.dumps(session.snapshot()))
    expected_next = session.advance()

    resumed = SpatialMatchSession(inputs, checkpoint)

    assert resumed.tuning == tuning
    assert resumed.advance() == expected_next


def test_spatial_game_reconciles_points_and_preserves_spatial_event_context():
    inputs = replace(
        fictional_exhibition_inputs(42),
        regulation_period_seconds=60,
        overtime_period_seconds=30,
    )
    result = simulate_spatial_game(inputs)
    event_points = {inputs.home.id: 0, inputs.away.id: 0}
    player_points = {inputs.home.id: 0, inputs.away.id: 0}

    assert result.engine_version == ENGINE_VERSION
    assert any(event.event_type == EventType.SHOT_CONTESTED for event in result.events)
    assert any(event.event_type == EventType.REBOUND for event in result.events)
    for event in result.events:
        if event.event_type in (EventType.SHOT_MADE, EventType.FREE_THROW_MADE):
            assert event.team_id is not None
            event_points[event.team_id] += event.points
    for line in result.player_box_scores:
        player_points[line.team_id] += line.points

    assert event_points == player_points
    assert result.home_points == event_points[inputs.home.id]
    assert result.away_points == event_points[inputs.away.id]
