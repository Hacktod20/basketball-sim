import json
from typing import Any

from basketball_sim.runtime.nba_sync import _write_player_profile


class _CaptureCursor:
    def __init__(self) -> None:
        self.params: tuple[Any, ...] | None = None

    def execute(self, _query: str, params: tuple[Any, ...]) -> None:
        self.params = params


def test_profile_derivation_does_not_invent_missing_physical_measurements():
    cursor = _CaptureCursor()
    _write_player_profile(
        cursor, (
            "player-1",
            2026,
            {
                "fg2_pct": 0.52,
                "fg3_pct": 0.38,
                "ft_pct": 0.84,
                "usg_pct": 0.21,
                "ts_pct": 0.57,
            },
            40,
            1200.0,
            None,
            None,
            None,
            None,
            None,
            "G",
        ),
    )

    assert cursor.params is not None
    profile = json.loads(cursor.params[1])
    source = json.loads(cursor.params[2])
    assert profile["three_point_shooting"] == 38
    assert profile["height_inches"] is None
    assert profile["weight_pounds"] is None
    assert profile["wingspan_inches"] is None
    assert profile["strength"] == 50
    assert profile["speed"] == 50
    assert profile["acceleration"] == 50
    assert source["nba_player_seasons"] == "2026"
    assert source["sample_size_games"] == 40
    assert source["physical_estimate_confidence"]["speed"] == 0
    assert "neutral due to missing validated speed measurements" in (
        source["estimates"]["speed"]
    )
