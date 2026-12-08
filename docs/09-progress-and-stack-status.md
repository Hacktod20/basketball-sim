# Basketball Sim — Progress and Stack Status

**Updated:** 7 December 2026  
**Purpose:** Record what is implemented, what is only a target design, and
what remains before Basketball Sim is an autonomous, persistent world.

> Historical status snapshot. The EC2 deployment, NBA data integration,
> spatial engine, calibration reports, and later reliability work described
> after this date supersede some statements below. See
> [Project Memory and Handoff](./PROJECT_MEMORY_AND_HANDOFF.md) for verified
> current state; this file is retained to preserve the earlier record.

## 1. Product direction

Basketball Sim is intended to be a server-owned basketball world. Its runtime,
not a browser, should own the calendar, tip-offs, game decisions, results,
standings, and history. The first competition target is a generated NBA-format
season on real-world time. Generated games must remain clearly distinct from
official NBA fixtures and results.

The engine is not an LLM or a text-generation system. It is intended to be a
deterministic, rules-and-state simulation. A later model may use calibrated
statistical probabilities, but its results must arise from game events and
state transitions, not a score selected at tip-off.

The goal of 100 or more concurrently active games is a capacity target to
measure across independent test worlds. It does not mean scheduling 100
overlapping games in one 30-team league.

## 2. Technology decisions

These are the chosen direction for the first implementation. Some components
are proposals for later phases, not installed or deployed services.

| Concern | Direction | Current status |
|---|---|---|
| Authoritative engine | CPython 3, deterministic domain simulation | Match prototype and checkpointed worker runtime implemented; not yet load- or integration-tested |
| Code organization | Lightweight DDD boundaries: match, competition, world; application and infrastructure adapters | Match and initial world-runtime boundaries implemented; competition progression remains incomplete |
| Durable source of truth | PostgreSQL, initially self-hosted on the existing host | PostgreSQL schema, migrations, and transaction-backed runtime code exist; host configuration is operator-managed and deployment is unverified |
| Durable job claims | PostgreSQL transactions/leases | Coordinator and worker lease code implemented; restart and concurrency behavior still require operator verification |
| Event fan-out | NATS JetStream after durable event commits | Planned; not installed |
| API/contracts | Small standard-library HTTP observer, psycopg 3 persistence | Read-only observation endpoints implemented; no public service deployment |
| Observer web app | Next.js, React, TypeScript | Future client; not started |
| Optional graphical observer | Godot 4/GDScript | Future phase; not started |
| Analytics/calibration | Python with NumPy/SciPy, Statsmodels, Polars/PyArrow, DuckDB, JupyterLab | Research target; not installed as engine dependencies |
| Initial deployment | Existing Amazon Linux 2023 EC2 starter | Host exists; latest runtime changes are not deployed |
| Future benchmark host | Fixed-performance Linux baseline around 8 vCPU/32 GiB | Measurement proposal only, not a capacity guarantee |

### Explicitly not selected for the first milestone

- **C++ or Rust:** defer until profiling proves a Python bottleneck against a
  defined, end-to-end capacity target.
- **Redis or another cache:** no cache initially. Add one only for a measured
  derived-read bottleneck; it must not become authoritative state.
- **A GPU:** not needed for the planned abstract-zone event simulation. Revisit
  only if server-side spatial simulation or video rendering becomes a
  requirement.
- **A blockchain:** not required for off-chain simulation, persistence, or
  event delivery.
- **LLM-based game decisions:** not part of the engine design.
- **A managed AWS database or extra compute:** not selected for the
  budget-constrained starter. Reassess after workload and cost measurements.

DDD means organizing the application around domain concepts and rules. It is
not a database or a requirement to split the project into microservices.

## 3. Existing project foundation

Before the current engine prototype, the project already included:

- Versioned seed data for 30 NBA franchise identities, including conference,
  division, and venue timezone fields.
- A deterministic regular-season opponent matrix and home/away allocation.
- Calendar placement constraints such as preventing same-team doubleheaders
  and limiting games in a rolling week.
- Standings aggregation from completed results, without inventing
  unverified tiebreak rules.
- Architecture and research documents covering basketball rules/modeling,
  persistence, runtime operations, schedule/world time, data rights, and the
  proposed stack.

This is structural schedule/competition groundwork. It is not a licensed
NBA roster or data import, nor proof that a complete 82-game schedule has
passed all required league-format validation.

## 4. Work completed in this implementation pass

### Match prototype

Added a standard-library Python prototype under `src/basketball_sim/`:

- `domain/match.py` defines immutable player/team/match inputs, event records,
  a seeded match runner, and player box-score outputs.
- `data/fictional_seed.py` creates deterministic fictional exhibition teams
  and player profiles. It does not import real NBA player statistics.
- `cli.py` exposes a command-line exhibition and offline batch runner; the
  `basketball-sim` command is registered in `pyproject.toml`.
- `tests/test_match_engine.py` checks deterministic replay, event ordering,
  score/box-score reconciliation, shot/rebound behavior, team input validation,
  checkpoint recovery, fatigue-driven substitutions, foul-out substitutions,
  and playing-time totals.

The prototype emits ordered events for game/period boundaries, possessions,
selected actions, turnovers, shots, shooting fouls/free throws, assists,
rebounds, personal fouls, foul-outs, substitutions, and final results. Fatigue accumulates while players
are on court and recovers while they are on the bench; it affects player
selection and outcome probabilities. Minutes are derived from simulated game
time. Its score and basic player box scores are calculated from those
outcomes. It uses a fixed random seed for repeatability.

The CLI can be run locally after installation:

```bash
python -m pip install -e '.[dev]'
basketball-sim --seed 20261207
basketball-sim --seed 20261207 --games 1000
```

### Documentation updated

- Clarified the prototype's limitations in the match-engine specification.
- Expanded the build plan with DDD boundaries, initial data/runtime decisions,
  current-host constraints, and the no-cache/no-native-language defaults.
- Clarified that the technology table is a target architecture, not a list of
  installed services, and that the current host is Amazon Linux rather than
  the proposed future Ubuntu benchmark host.
- Added prototype status and run instructions to the root README.

## 5. Current prototype limitations

This code is a first executable model, not an NBA-quality or production engine:

- It simulates an entire game in one synchronous call. It does not advance one
  persisted action at a time or pace events to real-world wall time.
- Its action durations consume simulated game clock only. The engine is not
  connected to a real-time world clock or scheduled tip-off service.
- It uses a small set of abstract actions and placeholder probability
  formulas. The values have not been calibrated against lawful reference data.
- Fatigue and substitutions are simplified prototype mechanics, not
  calibrated physiological models or a complete coaching/rotation policy.
- Foul-out tracking covers shooting fouls only; it does not yet model team
  foul bonuses, non-shooting foul types, or all disqualification edge cases.
- It has no injury/player availability or full possession/shot-clock/rules
  adjudication. If no eligible substitute exists, six-foul continuation is
  explicitly emitted as a prototype exception rather than full NBA handling.
- It does not yet cover the full NBA ruleset, referee/scorer judgments,
  complete team-foul/timeout state, all violations, or all special cases.
- The event/result state is in memory only. There is no snapshot recovery,
  PostgreSQL transaction, job claim, event outbox, or restart reconciliation.
- The current fictional rosters and scores are demonstrations only; plausible
  output is not evidence of statistical or rules accuracy.

The current engine must not be described as a live, autonomous season or as
NBA-calibrated.

## 6. Host and deployment status

The existing AWS starter, previously inspected through Systems Manager, is:

- Amazon Linux 2023 on a `t3a.medium` instance (2 vCPU, 4 GiB RAM).
- A 50-GiB encrypted root volume.
- Session Manager access, with no inbound security-group rules.
- Python 3.12, Git, and Docker already installed.
- The host is a budget-constrained development starter, not a demonstrated
  100-game machine. The documented approximate `$50/month` budget applies to
  this starter baseline, not to an independently verified total AWS bill.

Docker Compose was not available during the prior host inspection, and the
configured package repositories did not provide the Compose package checked.
No safe Compose installation or database deployment has been completed.

The repository on the host was previously at commit `abb5489`. The current
engine and documentation edits are local, uncommitted changes on `main`; they
have not been pushed to GitHub or installed on the host. No PostgreSQL
database, runtime service, NATS, API, cache, or observer client has been
started.

## 7. Verification and measurements

Current local verification:

- Full test suite: **14 passed** using `PYTHONPATH=src python3 -m pytest -q`
  on the local Python 3.14 environment.
- Ruff: **all checks passed**.
- A deterministic CLI smoke run completed for seed `20261207`; it produced
  fictional teams scoring 87–99, 1,232 events, and 34 turnovers. This is one
  illustrative run, not a calibration result.

An earlier, 100-game offline batch before the latest lineup refinement
completed at about 33 games/second, with a mean of about 108.5 points per team
and 1,305 events per game on that local workstation. An earlier first
1,000-game run produced implausibly high scores (about 226 per team), which
prompted a longer simulated action-clock interval. The 100-game result is not
a benchmark of the database, real-time runtime, AWS host, or current exact
revision. A new 1,000-game run after the latest changes has not been completed.

These measurements do not establish capacity for 100 live games. A valid
capacity test must include persistent event/state writes, workers, scheduling,
event delivery, and the agreed real-world pacing and latency targets.

## 8. Remaining work

Recommended order:

1. **Finish and calibrate the match model:** review event correctness, encode
   versioned rules from the exact rulebook, add targeted edge-case tests, then
   evaluate large seeded batches against lawful reference distributions.
2. **Make matches resumable:** expose explicit state transitions and snapshots
   including random-generator state, event sequence, clocks, and immutable
   input versions.
3. **Implement PostgreSQL persistence:** schema/migrations, repositories,
   atomic event/state/outbox writes, idempotent claims, and recovery tests.
4. **Build the autonomous world coordinator:** persist a generated schedule,
   launch due fixtures without a browser request, implement real-world timing,
   and define downtime/pause/reconciliation behavior.
5. **Deploy safely on the starter:** resolve Compose installation, keep DB and
   broker private, configure secrets/backups/restore, and run a persistent
   smoke test. Do not expose the database publicly.
6. **Add event fan-out and observer API/UI:** only after durable committed
   events and reconnect/replay behavior are reliable.
7. **Implement NBA Cup and postseason progression:** version each competition
   format and validate it independently from the match engine.
8. **Prove the capacity goal:** benchmark 100 concurrent game workloads with
   the full persistence and delivery path before resizing or claiming support.
9. **Resolve data rights:** use fictional profiles until the source, permitted
   storage, redistribution, and calibration rights for real-world data are
   documented.

For detailed acceptance criteria and architectural rationale, see [the build
plan](./06-build-and-validation-plan.md), [the technology stack](./07-technology-stack.md),
[the persistence design](./04-data-and-persistence.md), and [the runtime
design](./05-runtime-and-operations.md).
