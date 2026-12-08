# Basketball Sim

Basketball Sim is an autonomous basketball world. Its server owns fixtures,
tip-off times, match decisions, results, standings, and history. Clients will
observe the world; they will not start games or determine outcomes.

The first target is a generated NBA-format regular-season world operating on
real-world time. Generated fixtures and outcomes are distinct from the official
NBA schedule and results. The engine is being built around versioned rules,
player/team inputs, deterministic state transitions, and replayable events.

## Current implementation

- Versioned 30-team NBA franchise seed data with venue time zones.
- Deterministic regular-season opponent matrix and home/away allocation.
- Calendar placement with no same-team doubleheaders and a configurable
  rolling-week game limit.
- Completed-result standings aggregation, without inventing unverified
  tiebreak rankings.
- A deterministic 2D kinematic match model used by autonomous workers. It
  advances player positions and velocities in fixed 100 ms steps, with
  ball-carrying, pick-and-roll setup, drives, passes, contests and spatial
  rebounds. A versioned calibration runner compares simulation distributions
  with separate historical NBA training and validation periods; calibration
  results are experiments, not evidence of NBA accuracy.
- Imported NBA player identities, historical player-season and game-log data,
  daily roster snapshots, combine measurements and local team-logo assets.
  Runtime rosters use real NBA players and retain explicitly estimated
  low-confidence profiles when observed statistics are unavailable.
- JSON-checkpointed match sessions include spatial bodies, ball state, clocks,
  player box scores, event sequence and random-generator state.
- A PostgreSQL runtime package for world initialization, due-fixture scheduling,
  leased independent workers, committed event history and read-only observation.
- The deployed runtime uses separate coordinator, match-worker and observer API
  systemd services.

The detailed product, licensing, data, and deployment decisions are in
[`docs/`](docs/README.md).

For the verified current deployment, infrastructure access, imported-data
inventory, calibration results, known limitations, and the exact next
operator action, start with the
[Project Memory and Handoff](docs/PROJECT_MEMORY_AND_HANDOFF.md).

## Development

Requires CPython 3.12–3.14.

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
```

The authoritative runtime requires PostgreSQL. There is no SQLite fallback.
Configure its connection using `BASKETBALL_SIM_DATABASE_URL`; do not commit
credentials. Read the [runtime setup and operator guide](docs/12-runtime-setup.md)
before starting coordinator or workers.

Refresh derived profiles from the already imported database without contacting
external data sources, or run the reproducible history calibration experiment:

```bash
basketball-sim-nba-profiles
basketball-sim-calibrate --training-games-per-candidate 24 \
  --validation-games 120 --output calibration-report.json
```

The calibration runner tunes only training-period samples and reports
independent validation comparisons; it does not change deployed simulation
defaults automatically.

Run a deterministic generated-profile exhibition or a seeded batch. The spatial
engine is the default; `--engine baseline` selects the previous possession
prototype for comparison:

```bash
python -m pip install -e '.[dev]'
basketball-sim --seed 20261207
basketball-sim --seed 20261207 --games 1000
basketball-sim --seed 20261207 --engine baseline
```

The engine domain is independent of its future PostgreSQL persistence,
but the autonomous runtime is a separate PostgreSQL-backed process. Its API is
an observer: it does not start or control games.
