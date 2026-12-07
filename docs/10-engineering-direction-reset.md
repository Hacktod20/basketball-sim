# Basketball Sim - Engineering Direction Reset

**Status:** Proposed direction for review
**Date:** 7 December 2026
**Supersedes:** Architecture choices presented only as implementation preference
**Implementation status:** No implementation or infrastructure replacement is authorized by this document

## A. Product and simulation vision

Basketball Sim is an autonomous, persistent virtual basketball world. The runtime
owns:

- world time and scheduling;
- teams, players, rosters and player condition;
- competitions, fixtures and qualification;
- match state, decisions, rules and events;
- committed history, standings and statistics;
- recovery after process or host failure.

The observer website is a read-only projection. It must not start, pause, retry
or determine a match. A browser refresh, API outage or live-subscriber failure
must leave the authoritative runtime unchanged.

The system is organized around commitments, not requests:

```text
schedule is due
  -> world coordinator claims work
  -> match worker restores authoritative state
  -> engine resolves basketball transitions
  -> events, state and read projections commit together or recover from outbox
  -> competition consumes an immutable completed result
  -> world advances to the next due operation
```

The first useful end-to-end product is a generated fictional NBA-format season,
not an imitation of official NBA data or a live sports feed. Real franchise
names, player identities and statistics are not assumed to be licensed.

## B. Research and architecture alternatives

### Language findings

| Technology | Relevant strength | Limiting factor | Initial use |
|---|---|---|---|
| CPython 3.12+ | Fast development, strong ecosystem, isolation of domain code | GIL/process model limits ordinary threads for CPU work; measured bottlenecks are possible | Authoritative engine and orchestration pilot |
| C++20/23 | Native threads, memory control, SIMD and numerical libraries | Build/runtime safety complexity and slower iteration | Later hot-path replacement behind stable contracts |
| Rust | Memory safety, strong concurrency types, Tokio/Rayon ecosystems | Training, ecosystem integration and rewrite cost | Evaluate only if a Python native boundary is inadequate |
| C#/.NET | Worker-host supervision, channels/TPL, cross-platform deployment | Larger rewrite with no demonstrated advantage over the current prototype | Alternative if the team selects .NET as a production platform |
| Python analytics stack | NumPy/SciPy/Statsmodels/Polars calibration workflows | Not sufficient evidence to make Python the default for every CPU workload | Offline analysis and model calibration |
| Fortran | Numerical vectorisation for very large scientific workloads | No meaningful role in event-by-event basketball; toolchain burden | Not selected |

Primary rationale:

- Python's `asyncio` is appropriate for I/O concurrency, while `multiprocessing`
  provides process-based CPU parallelism [Python asyncio](https://docs.python.org/3/library/asyncio.html)
  [Python multiprocessing](https://docs.python.org/3/library/multiprocessing.html).
- Tokio distinguishes I/O concurrency from CPU parallelism and identifies
  Rayon or ordinary thread pools as the better fit for CPU work
  [Tokio tutorial](https://tokio.rs/tokio/tutorial).
- Modern C++ provides native threads and standard concurrency primitives
  [cppreference std::thread](https://en.cppreference.com/w/cpp/thread/thread).
- .NET offers the Generic Host and `IHostedService`/`BackgroundService` for
  supervised long-running processes
  [.NET Worker Services](https://learn.microsoft.com/en-us/dotnet/core/extensions/workers).

No claim is made that C++, Rust or .NET is faster without a measured workload.
They are alternatives to be activated only by measured bottlenecks or team
operational need.

### Architecture A - Compiled monolith

A single process contains the world coordinator, match engine and competition
engine. Multiple OS threads or worker processes use shared immutable match
inputs and isolated mutable match state.

- **Languages:** C++ or Rust, optional Python calibration.
- **Scheduling:** in-process heap for discrete events plus database due-fixture
  queries.
- **Memory:** match pools or ECS-style dense state; snapshots on demand.
- **Persistence:** PostgreSQL plus append-only event/snapshot tables.
- **Communication:** in-process channels and an optional outbox.
- **Recovery:** snapshots and replay.
- **Advantages:** low network overhead, simple deployment, strong state ownership.
- **Disadvantages:** native implementation cost, crash isolation, language and
  tooling burden.
- **Most likely role:** later replacement of the engine hot path, not first
  implementation.

### Architecture B - Python modular monolith

One supervised application process hosts the Python match, competition and world
domains; background processes perform CPU-heavy work. Storage and external
communication are adapters.

- **Languages:** CPython for runtime; Python numerical stack for offline work;
  TypeScript only for a later observer.
- **Scheduling:** database due-work queries, a world-clock coordinator and
  bounded match jobs.
- **Memory:** one process-owned Python state object per live match.
- **Persistence:** PostgreSQL transactions, snapshots, events and outbox.
- **Communication:** PostgreSQL for control; NATS JetStream only for committed
  event fan-out.
- **Recovery:** durable claims, snapshots and deterministic replay.
- **Advantages:** shortest path to a measured autonomous runtime, code
  reuse, low deployment complexity.
- **Disadvantages:** GIL/process constraints and possible rewrite pressure at
  high CPU or event rates.
- **Most likely role:** selected first implementation.

### Architecture C - Distributed simulation platform

Separate coordinator, match workers and read services communicate through
durable jobs and events.

- **Languages:** one or more compiled engines behind versioned contracts.
- **Scheduling:** distributed leader leases and worker queues.
- **Memory:** isolated worker memory with snapshots/checkpoints.
- **Persistence:** PostgreSQL or another transactional store for authoritative
  control/state.
- **Communication:** NATS/Kafka/RabbitMQ-class broker for jobs or event
  publication.
- **Recovery:** leases, acknowledgements, replay and reconciliation.
- **Advantages:** independent scaling and failure isolation.
- **Disadvantages:** operational complexity, duplicate claims, ordering and
  transaction boundaries across services.
- **Most likely role:** deferred until a single host is measurably insufficient.

Architecture B wins the first phase because the greatest unknown is basketball
correctness, not a missing distributed scale mechanism. Architecture C is
reserved for measured scale or availability requirements.

## C. Recommended system architecture

### Component diagram

```text
                    +-------------------------------+
                    | Explicit configuration / CLI |
                    +---------------+---------------+
                                    |
                                    v
+----------------+     +------------+-------------+     +----------------+
| Match domain   |<----| World/application runtime |---->| Competition    |
| pure state     |     | coordinator + workers     |     | domain         |
+-------+--------+     +-------------+------------+     +-------+--------+
        |                            |                          |
        | immutable inputs           | job/lease/outbox         | standings/
        v                            v                          v
+---------------------------------------------------------------+
| PostgreSQL: world, fixtures, jobs, leases, events, snapshots   |
+-------------------------------+-------------------------------+
                                | committed outbox
                                v
                       +--------+--------+
                       | NATS JetStream  | (deferred)
                       +--------+--------+
                                |
                                v
                       read API / WebSocket / observer
```

### Data and execution flow

1. Configuration creates a season and freezes a schedule profile.
2. The coordinator wakes for the next due fixture or reconciliation interval.
3. It durably claims a fixture/job and activates immutable match inputs.
4. A worker loads the latest snapshot and state.
5. The match engine returns ordered events and a next state.
6. Events, state, snapshot policy and outbox rows commit in one PostgreSQL
   transaction.
7. A committed-result consumer advances the competition.
8. The outbox dispatcher publishes only committed events.
9. Read APIs and clients consume projections and replay state.

### Responsibilities

- **Match engine:** clocks, possession, actions, rules, player state and event
  accounting.
- **Player engine:** persistent attributes, availability, fatigue, development
  and role profiles.
- **Team engine:** rosters, tactics, lineup policy and team tendencies.
- **Competition engine:** season, standings, Cup, Play-In, playoff and
  qualification transitions.
- **World coordinator:** leadership, due work, reconciliation and world clock.
- **Infrastructure:** leases, jobs, snapshots, events, publication, API and
  observability.

Each boundary can be a Python package inside the monolith. It is not a service
boundary or a reason to deploy a separate process.

## D. Simulation runtime specification

### Time model

Separate:

- **wall time:** UTC host/world time;
- **world schedule time:** persisted fixture and competition deadlines;
- **game clock:** period and shot clocks;
- **match elapsed time:** wall time consumed by actions and stoppages.

Use a hybrid model:

- discrete events for possessions, whistles, fouls, rebounds and substitutions;
- bounded 1-second or less wall-clock wakeups for due jobs, not match animation;
- fixed internal model steps only where a transition requires a bounded interval;
- real-world pacing for the first live runtime;
- an offline same-transition runner for accelerated batch analysis.

The live runner must expose `advance_to(world_time)` and record both wall and
game time. Missed wall-time targets produce lag metrics and an explicit
catch-up policy. The policy must never invent a final score or silently discard
events.

### Runtime loop

```text
coordinator:
  select next due fixture/transition
  acquire durable lease
  claim bounded work
  wake at next deadline or reconciliation interval

worker:
  lock/claim match
  load snapshot + events after snapshot
  advance bounded match interval
  write events/state/outbox atomically
  release or retain claimed job
```

Use at least 1 match worker process on the starter. Parallel workers are enabled
only after the match commit path and recovery are correct. Match CPU work is
isolated per match; no worker holds an OS process or thread per game by default.

### Catch-up policy

For a restart or lag:

1. stop presenting the match as live if authoritative time cannot be trusted;
2. restore the latest snapshot;
3. replay later events;
4. advance only through valid deterministic transitions;
5. choose a policy for downtime: replay elapsed scheduled pacing, cap work per
   batch and continue, or explicitly pause by world policy;
6. publish lag and recovery status.

The first policy must be configured, not inferred. Missing wall time is not
permission to start or finish a match as if the time was normal.

## E. Match engine specification

### State

A restorable match state includes period, game clock, shot clock, possession,
active lineups, bench, fatigue, fouls, team fouls, score, timeout state,
inbound/alternating possession state, free-throw sequences, event sequence,
PRNG state, ruleset and engine versions.

Player state includes physical profile, role, position flexibility, stamina,
fatigue, injury state, foul state, availability and tactical responsibilities.
These fields are not decorative: an implemented transition must read at least
one when it influences a probability or legality decision.

### Spatial fidelity

The first model is an abstract region/court model, not a full 2D physics engine:

- rim, restricted area, paint, midrange, corner/wing/top three;
- backcourt/frontcourt;
- inbound and sideline/baseline locations;
- simple defender contest and passing-lane pressure.

It can later add positions and vectors. The first implementation must not emit
collisions, precise footwork or rendered trajectories that it cannot represent.
If detailed movement is introduced, a researched spatial/physics library will be
evaluated at that milestone.

### Decision model

Use utility or rule-based action selection inside an explicit hierarchy:

```text
game situation
  -> team tactic
  -> lineup/role context
  -> fatigue/foul state
  -> action candidate set
  -> utility and constrained random choice
  -> outcome model
  -> rules adjudication
```

A behaviour tree or finite-state machine is appropriate for possession phases.
Utility scoring is appropriate for candidate action choice. LLMs are not
authoritative decision engines.

### Rules boundaries

Keep the event occurrence, official adjudication and consequence as separate
records:

```text
FOUL_ACTION_OCCURRED
  -> FOUL_CALLED with adjudication context
  -> consequence sequence (free throws, possession, foul counts)
```

Version the exact ruleset and competition edition. NBA 2026-27 rule content must
be read from the official source before each test is considered implemented
[NBA official rulebook](https://official.nba.com/rulebook/).

### Determinism

Identity and replay require:

```text
match seed
+ PRNG implementation/key/counter state
+ engine/model version
+ ruleset version
+ immutable match inputs
+ event schema version
```

The prototype currently uses `random.Random(seed)`. This is replayable for the
tested runtime but must not be used as a cross-language contract unless the
generator implementation is formally pinned and its state snapshot format is
specified.

## F. World and competition engine specification

World, team and competition state are independent:

- **world:** active worlds, calendar, leadership, global policy;
- **team:** stable team identity, season roster, profile and tactical policy;
- **player:** stable identity and versioned effective-dated profile;
- **competition:** format, schedule, stages, standings and qualification;
- **match:** frozen inputs and live state.

### NBA-format baseline

The existing schedule code proves 1,230 fixtures, 82 games/team and 41
home games/team under its own deterministic formula. It is structural seed
work, not a verified licensed or official league schedule. Its profile must
remain `nba-82-generated-v1` until opponent, home/away and calendar constraints
are independently validated.

The NBA official 30-team/82-game baseline is 1,230 regular-season games
[NBA 2026-27 schedule article](https://www.nba.com/news/2026-27-nba-schedule).
Specific cross-year schedule rules require current-source validation.

Competition modules:

1. regular season and standings;
2. NBA Cup/other cup format with edition-specific tie-breakers;
3. Play-In;
4. playoffs and series;
5. separate future league/world formats.

The Cup 2026 structure, if used, must be verified against the edition-specific
NBA Cup page [NBA Cup 101](https://www.nba.com/news/nba-cup-101). It must not
be hardcoded in the match engine.

## G. Persistence and recovery specification

PostgreSQL is the recommended durable authority for the initial phase:

- constraints and transactions support fixture/result invariants;
- unique `(match_id, sequence)` prevents duplicate events;
- read committed or serializable isolation is selected per transaction;
- MVCC and row locks support concurrent, independent matches
  [PostgreSQL transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html).

### Authoritative write transaction

```text
BEGIN
  lock expected match/sequence
  append events
  update match snapshot and state
  update work state
  insert outbox rows
COMMIT
```

Publication occurs after commit. Retries use event IDs/sequences for
deduplication.

### Failure behavior

| Failure | Required behavior |
|---|---|
| Worker crash | claim expires; another worker restores latest snapshot |
| Host reboot | systemd restart; coordinator reacquires leadership; reconcile fixtures |
| Database outage | stop readiness for writes; no in-memory durable success |
| Broker outage | committed events remain in PostgreSQL; outbox retries |
| Split workers | lease/state version prevents duplicate match advancement |
| Snapshot corruption | try prior valid snapshot; do not restart the match |
| Offline duration | bounded catch-up and explicit recovery policy |
| Corrupt/reject event | fail closed and surface recovery incident |

PostgreSQL backup methods include SQL dumps, file-system backup and continuous
archiving [PostgreSQL backup and restore](https://www.postgresql.org/docs/current/backup.html).
Every production backup policy requires a restore test. Snapshot retention and
event retention are separate policies.

Redis is not authoritative and is not selected for the baseline. Kafka, RabbitMQ
and NATS JetStream are not required until live fan-out or independent service
scale proves their need.

## H. Computational infrastructure specification

### Workload classification

Only match calculations and batch calibration are CPU work. PostgreSQL writes,
snapshots and event publication are I/O and transaction work. Rendering and
browser fan-out are presentation work.

The first engine uses:

- one thread/process for I/O coordination;
- separate worker processes for CPU-heavy matches when profiled;
- a bounded per-worker batch size;
- no process per match.

An ECS is useful only for dense spatial state. The first zone-based prototype
does not justify ECS complexity. Data-oriented arrays become useful if detailed
spatial updates dominate.

### Memory

- each match state: target snapshot size must be measured;
- each player: current attributes plus roster-reference data;
- event history: append-only PostgreSQL rows;
- snapshots: bounded interval plus final snapshot;
- cache: derived rebuildable projections only.

Do not claim memory support for "thousands of players" until allocated state
size and snapshots are benchmarked. Use a fixed representation and monitor
resident memory.

### Machine profiles

| Profile | Example | Verified versus projection |
|---|---|---|
| Local development | 4+ cores, 8+ GiB, 20+ GiB SSD | local workstation recommendation, not measured |
| Existing starter | EC2 `t3a.medium`, 2 vCPU, 4 GiB, 50-GiB gp3, Amazon Linux 2023 | host was reported in the repository; T instances are burstable and must be capacity-tested [AWS burstable instances](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-performance-instances.html) |
| Minimum autonomous pilot | fixed 2-4 vCPU, 8 GiB, encrypted SSD | projection until benchmarked |
| Intermediate multi-competition | 4-8 vCPU, 16-32 GiB, managed or separated PostgreSQL | projection |
| Larger production | scale after measured I/O/CPU bottleneck; separate workers/database/gateway | not specified or claimed |

The AWS MCP source lookup was unavailable at implementation time because the
MCP proxy rejected the active protocol version. Machine values in this package
are therefore not an AWS account verification.

## I. Deployment and operations specification

### Initial host

The existing Amazon Linux 2023 EC2 host remains an unreviewed deployment target.
Before deployment:

- provision or validate host with infrastructure-as-code;
- run as a non-root service;
- use systemd with restart and shutdown policies;
- keep PostgreSQL and workers private;
- remove public DB/network access;
- use instance workload identity and protected secret storage;
- keep backups independent of the host;
- configure health, logs and metrics.

The AWS EC2 host is burstable. For sustained CPU and database writes, compare
fixed-performance options and measure credits, CPU and storage I/O. EBS is
chosen by transactional I/O profile, not familiarity
[Amazon EBS volume types](https://docs.aws.amazon.com/ebs/latest/userguide/ebs-volume-types.html).

### Health

Expose separate liveness, readiness and world status:

- liveness: process is responding;
- readiness: database and required control components are writable;
- world status: leader, next deadline, active matches, lag, restart count and
  degraded reason.

### Security and backup

- no public database port;
- migration-only schema changes;
- explicit production mutation permissions;
- no world control through public API;
- encrypted backups and restore tests;
- host and application credentials separated;
- Session Manager/audited administration instead of inbound SSH.

## J. Performance and validation plan

### Benchmarks

The benchmark is not a batch of pure in-memory matches. It must include:

1. production-equivalent match transitions;
2. PostgreSQL event/state/snapshot transactions;
3. worker lease/claim and retry;
4. outbox and broker publication if enabled;
5. read API and reconnect replay if enabled;
6. host and database resource measurement.

Required workload definitions:

- active independent matches;
- events per match;
- event size;
- snapshot interval;
- real-world pace;
- subscriber count;
- database and broker latency;
- recovery duration.

### Initial targets

Targets are acceptance gates, not claims:

| Gate | Initial acceptance target |
|---|---|
| Determinism | 100 replays produce identical event sequence and final state |
| Match invariants | every game passes score/stat/clock/possession reconciliation |
| Crash recovery | no lost or duplicate event after kill/restart |
| Coordinator | 100 due fixtures claimed once and completed under test policy |
| Live pacing | p95 simulation lag remains below configured threshold |
| Offline catch-up | bounded recovery duration recorded and within pilot target |
| 100-game load | full persistence path sustained for a documented duration |

Final numeric throughput targets may be set only after a baseline machine and
workload are defined. The 100-game requirement refers to independent load-test
worlds, not 100 simultaneous games in a 30-team season.

### Validation layers

- property tests for score and event accounting;
- Hypothesis-style transition/state invariants;
- seeded replay tests;
- rules tests with exact NBA section references;
- schedule structural validation;
- competition tie-break tests;
- fault-injection tests;
- restore tests;
- 100-game and stress benchmarks.

## K. Phased implementation roadmap

### Milestone 1 - Match transition proof

Turn the existing prototype from a synchronous batch runner into an explicit
`step/advance_to` state transition API. Preserve the CLI and batch runner.

Acceptance:

- no untracked state mutation;
- complete PRNG state snapshot;
- 100 deterministic replay cases;
- score/stat reconciliation;
- no database dependency.

### Milestone 2 - Persistent one-match runtime

Add match input snapshot, PostgreSQL event/state/outbox and a single worker.

Acceptance:

- crash between commit and publication does not lose/double publish;
- kill and restart resumes sequence;
- old result cannot be replayed twice.

### Milestone 3 - Autonomous world clock

Add the coordinator and due-fixture jobs.

Acceptance:

- fixture starts without browser/API;
- restart reconciles live/scheduled/finished work;
- schedule, clock and result survive host restart.

### Milestone 4 - Competition progression

Use the existing 30-team seed and schedule generator, standings and a real
NBA-format season profile.

Acceptance:

- 1,230 fixtures validate;
- 82 games/team and 41 home games/team;
- standings derive only from completed results;
- Cup and postseason remain separate versioned modules.

### Milestone 5 - Rules/player depth

Add substitutions, fatigue, availability, fouls, shot clock, overtime and
lineup decisions incrementally.

Acceptance:

- exact rule tests;
- every transition has versioned source/expectation;
- player state changes influence decisions.

### Milestone 6 - Full operations and observer

Add API, outbox/JetStream, reconnect replay, UI, monitoring, backups and restore.

Acceptance:

- browser/API loss has no effect on world progress;
- reconnect replay is complete;
- restore test passes.

### Milestone 7 - Capacity and native optimization

Benchmark the complete persistence path, add workers or native hot paths only
from evidence, and select a scale topology.

Acceptance:

- measured 100-game workload;
- headroom and bottleneck report;
- native rewrite has an interface-level parity gate.

## L. Technology decision register

See [11 - Technology Decision Register](./11-technology-decision-register.md).

## Existing component disposition

| Existing component | Disposition | Reason |
|---|---|---|
| `src/basketball_sim/league.py` | Reuse | Stable 30-franchise seed, conferences/divisions/timezones |
| `src/basketball_sim/schedule.py` | Reuse and harden | Deterministic structural fixture generator and validator; profile is not yet official |
| `src/basketball_sim/standings.py` | Reuse | Eventual standings projection primitive; tiebreakers remain separate |
| `src/basketball_sim/domain/match.py` | Modify | Useful deterministic event scaffold; lacks persistence and complete live state |
| `src/basketball_sim/data/fictional_seed.py` | Reuse | Fictional data is appropriate for first engine milestones |
| `src/basketball_sim/cli.py` | Retain for offline use | It proves match behavior but must not become runtime control |
| `pyproject.toml` | Reuse initially | CPython package layout is sufficient; dependencies remain minimal |
| `docs/02` through `docs/09` | Reuse and reconcile | They contain useful proposals and status, but reset decisions are authoritative |
| FastAPI/SQLAlchemy/NATS design | Defer | No implementation exists and no dependency is required for pure engine proof |
| AWS starter CloudFormation | Hold, not redeploy automatically | It is a budget development host; no irreversible replacement was requested |

This reset intentionally changes no running infrastructure and deletes no source
implementation.
