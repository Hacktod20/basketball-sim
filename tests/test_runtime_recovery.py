from __future__ import annotations

import hashlib
import json

from basketball_sim.data.fictional_seed import fictional_exhibition_inputs
from basketball_sim.domain.spatial import SpatialMatchSession
from basketball_sim.runtime import world
from basketball_sim.runtime.world import _match_seed, _restore_match_session


class _RoundCursor:
    def __init__(
        self,
        *,
        current: tuple[object, ...],
        fixture_counts: tuple[int, int] = (15, 15),
        break_elapsed: bool = False,
        next_round: tuple[int] | None = None,
    ) -> None:
        self.current = current
        self.fixture_counts = fixture_counts
        self.break_elapsed = break_elapsed
        self.next_round = next_round
        self.rowcount = 0
        self.result: tuple[object, ...] | None = None
        self.updates: list[tuple[str, tuple[object, ...]]] = []

    def __enter__(self) -> _RoundCursor:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def execute(self, query: str, params: tuple[object, ...] = ()) -> None:
        if "SELECT round_number,status,break_ends_at" in query:
            self.result = self.current
        elif "SELECT count(*),count(*) FILTER" in query:
            self.result = self.fixture_counts
        elif "SELECT now() >= %s" in query:
            self.result = (self.break_elapsed,)
        elif "SELECT round_number FROM competition_rounds" in query:
            self.result = self.next_round
        elif query.lstrip().startswith("UPDATE competition_rounds"):
            self.updates.append((query, params))
            self.rowcount = 1
        else:
            raise AssertionError(f"Unexpected round query: {query}")

    def fetchone(self) -> tuple[object, ...] | None:
        return self.result


class _RoundConnection:
    def __init__(self, cursor: _RoundCursor) -> None:
        self._cursor = cursor

    def __enter__(self) -> _RoundConnection:
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def cursor(self) -> _RoundCursor:
        return self._cursor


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


def test_round_waits_until_every_fixture_has_finished(monkeypatch) -> None:
    cursor = _RoundCursor(
        current=(1, "active", None),
        fixture_counts=(15, 14),
    )
    monkeypatch.setattr(world, "connect", lambda: _RoundConnection(cursor))

    advanced = world.advance_competition_round()

    assert not advanced
    assert cursor.updates == []


def test_round_starts_configured_break_only_after_all_fixtures_finish(monkeypatch) -> None:
    cursor = _RoundCursor(current=(1, "active", None))
    monkeypatch.setattr(world, "connect", lambda: _RoundConnection(cursor))
    monkeypatch.setattr(world, "INTERROUND_BREAK_SECONDS", 600)

    advanced = world.advance_competition_round()

    assert advanced
    assert len(cursor.updates) == 1
    assert cursor.updates[0][1][0] == 600
    assert "status='intermission'" in cursor.updates[0][0]


def test_expired_break_activates_next_round(monkeypatch) -> None:
    cursor = _RoundCursor(
        current=(1, "intermission", "break-end"),
        break_elapsed=True,
        next_round=(2,),
    )
    monkeypatch.setattr(world, "connect", lambda: _RoundConnection(cursor))

    advanced = world.advance_competition_round()

    assert advanced
    assert len(cursor.updates) == 2
    assert "status='completed'" in cursor.updates[0][0]
    assert "status='active'" in cursor.updates[1][0]


def test_starting_fixture_persists_match_start_timestamp(monkeypatch) -> None:
    inputs = fictional_exhibition_inputs(123456)

    class _StartCursor:
        def __init__(self) -> None:
            self.result: tuple[object, ...] | None = None
            self.rowcount = 0
            self.match_insert = ""

        def __enter__(self) -> _StartCursor:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def execute(self, query: str, params: tuple[object, ...] = ()) -> None:
            statement = query.lstrip()
            if statement.startswith("SELECT 1 FROM fixtures"):
                self.result = (1,)
            elif statement.startswith("INSERT INTO matches"):
                self.match_insert = " ".join(query.split())
                self.rowcount = 1
                self.result = None
            elif statement.startswith("INSERT INTO match_events"):
                self.result = (params[3],)
            else:
                self.rowcount = 1
                self.result = None

        def fetchone(self) -> tuple[object, ...] | None:
            return self.result

    cursor = _StartCursor()

    class _StartConnection:
        def __enter__(self) -> _StartConnection:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def cursor(self) -> _StartCursor:
            return cursor

    monkeypatch.setattr(world, "connect", lambda: _StartConnection())
    monkeypatch.setattr(world, "_match_inputs", lambda *_: inputs)

    assert world.start_fixture("fixture-1", "worker-1", "home", "away")

    assert "next_step_at,started_at" in cursor.match_insert
    assert "now()+(%s * interval '1 second'),now())" in cursor.match_insert
