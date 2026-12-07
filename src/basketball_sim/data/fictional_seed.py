"""Clearly fictional exhibition inputs for the first engine prototype."""

from __future__ import annotations

import random

from basketball_sim.domain.match import MatchInputs, PlayerProfile, TeamProfile

_PLAYER_NAMES = (
    "Jordan Rivers",
    "Malik Stone",
    "Andre West",
    "Cameron Brooks",
    "Devin Price",
    "Eli Porter",
    "Noah Grant",
    "Trey Bishop",
)


def fictional_exhibition_inputs(seed: int = 20261207) -> MatchInputs:
    """Create reproducible fictional rosters; no real-player data is used."""
    rng = random.Random(seed ^ 0x5EED)

    def make_team(team_id: str, display_name: str, prefix: str) -> TeamProfile:
        players = tuple(
            PlayerProfile(
                id=f"{prefix}-player-{index:02d}",
                name=f"{name} {prefix}",
                rim_shooting=rng.randint(42, 84),
                midrange_shooting=rng.randint(35, 78),
                three_point_shooting=rng.randint(36, 82),
                free_throw_shooting=rng.randint(58, 94),
                ball_handling=rng.randint(38, 86),
                passing=rng.randint(35, 84),
                offensive_rebounding=rng.randint(32, 82),
                defensive_rebounding=rng.randint(34, 84),
                defense=rng.randint(36, 86),
                usage=rng.randint(35, 80),
                stamina=rng.randint(55, 95),
                decision_making=rng.randint(35, 90),
            )
            for index, name in enumerate(_PLAYER_NAMES, start=1)
        )
        return TeamProfile(
            id=team_id,
            display_name=display_name,
            players=players,
            starting_five_ids=tuple(player.id for player in players[:5]),
            three_point_tendency=35 + rng.randint(-4, 6),
        )

    home = make_team("harbor-city", "Harbor City Comets", "HCC")
    away = make_team("north-valley", "North Valley Owls", "NVO")
    return MatchInputs(
        match_id=f"fictional-exhibition-{seed}",
        home=home,
        away=away,
        seed=seed,
    )
