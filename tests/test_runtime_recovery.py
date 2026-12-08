import hashlib
import json

from basketball_sim.data.fictional_seed import fictional_exhibition_inputs
from basketball_sim.domain.spatial import SpatialMatchSession
from basketball_sim.runtime.world import _match_seed, _restore_match_session


def test_durable_match_seed_fits_postgresql_signed_bigint():
    seed = _match_seed("13119a383e707f391d2d1d510297ae6a", "recovery-smoke-season")

    assert 0 <= seed <= 2**63 - 1
    assert seed == _match_seed(
        "13119a383e707f391d2d1d510297ae6a", "recovery-smoke-season"
    )


def test_runtime_restores_persisted_previous_spatial_engine_snapshot():
    inputs = fictional_exhibition_inputs(7919)
    session = SpatialMatchSession(inputs)
    session.advance()
    snapshot = json.loads(json.dumps(session.snapshot()))
    snapshot["engine_version"] = "match-spatial-0.2.0"
    snapshot.pop("checksum")
    snapshot["checksum"] = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

    resumed = _restore_match_session(inputs, snapshot, "match-spatial-0.2.0")

    assert isinstance(resumed, SpatialMatchSession)
    assert resumed.advance().event_sequence > 0
