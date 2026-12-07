import pytest

from basketball_sim.standings import CompletedGameResult, calculate_records


def test_records_aggregate_completed_results_without_inventing_tiebreak_rank():
    results = [
        CompletedGameResult("g1", "home", "away", 110, 102),
        CompletedGameResult("g2", "away", "home", 98, 91),
    ]
    records = calculate_records(["home", "away", "idle"], results)

    assert (records["home"].wins, records["home"].losses) == (1, 1)
    assert (records["away"].wins, records["away"].losses) == (1, 1)
    assert records["home"].points_for == 201
    assert records["home"].points_against == 200
    assert records["idle"].games_played == 0


def test_duplicate_completed_fixture_is_rejected():
    game = CompletedGameResult("g1", "home", "away", 100, 99)
    with pytest.raises(ValueError, match="duplicate completed result"):
        calculate_records(["home", "away"], [game, game])


def test_tied_final_score_is_rejected():
    with pytest.raises(ValueError, match="cannot end tied"):
        CompletedGameResult("g1", "home", "away", 100, 100)
