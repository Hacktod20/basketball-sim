import json
from pathlib import Path

from basketball_sim.runtime.nba_sync import _resolve_player_id


def test_all_nba_assets_are_mapped():
    manifest_path = Path("frontend/public/nba/logo-manifest.json")
    manifest = json.loads(manifest_path.read_text())
    teams = manifest["teams"]

    assert len(teams) == 30
    assert len({team["team_id"] for team in teams}) == 30
    assert len({team["abbreviation"] for team in teams}) == 30
    for team in teams:
        asset = Path(team["asset_path"])
        assert asset.is_file()
        assert asset.stat().st_size > 0


def test_combine_player_id_precedes_name_and_ambiguous_names_are_skipped():
    known_ids = {"100", "200"}
    ids_by_name = {
        "same name": ["100", "200"],
        "unique name": ["200"],
    }

    assert _resolve_player_id("100", "Same Name", known_ids, ids_by_name) == "100"
    assert _resolve_player_id(None, "Same Name", known_ids, ids_by_name) is None
    assert _resolve_player_id(None, "Unique Name", known_ids, ids_by_name) == "200"
