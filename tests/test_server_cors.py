from basketball_sim.runtime.server import _parse_allowed_origins


def test_allowed_origins_parse_multiple_exact_origins() -> None:
    allowed = _parse_allowed_origins(
        "https://basketball.muizdev.xyz, https://basketball.uselog.xyz"
    )

    assert allowed == frozenset({
        "https://basketball.muizdev.xyz",
        "https://basketball.uselog.xyz",
    })
    assert "https://basketball.muizdev.xyz.attacker.test" not in allowed


def test_allowed_origins_ignore_empty_entries() -> None:
    assert _parse_allowed_origins(" , https://basketball.muizdev.xyz, ") == frozenset({
        "https://basketball.muizdev.xyz",
    })
