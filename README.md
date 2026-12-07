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

The detailed product, licensing, data, and deployment decisions are in
[`docs/`](docs/README.md).

## Development

Requires CPython 3.12–3.14.

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[dev]'
pytest
```

The initial runtime package uses only the Python standard library. Database,
broker, API, and rendering dependencies will be added when their implementation
phases begin.
