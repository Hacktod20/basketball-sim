# Basketball Sim — Technology Stack Decision

**Status:** Production-oriented target baseline; only the initial Python starter host exists today
**Basis:** [01 — Basketball knowledge, rules and simulation research](./01.md)  
**Scope:** Autonomous world runtime, 100+ active games, statistical research,
durable events, live delivery, and a future graphical observer.

**Product direction now selected:** generate an NBA-format schedule rather than
importing official fixture dates, and run it on real-world time. The schedule
and engine still need a separately versioned, researched timing/competition
profile.

## 1. Decision summary

Basketball Sim is not just a game loop or a browser application. It must support
several workloads at once:

1. A deterministic rules/action engine for each game.
2. Statistical model research and batch calibration across many games.
3. An autonomous scheduler and worker pool that can keep 100+ games active.
4. Durable, ordered match events and snapshots.
5. Competition tables, Cup tiebreaks, qualification, and bracket progression.
6. Live event fan-out to many disconnected/reconnecting observers.
7. Eventually, a graphical court renderer that does not own the result.

The recommended baseline is:

| Layer | Recommended technology |
|---|---|
| Authoritative simulation and world services | CPython 3, with a custom deterministic event/state engine |
| Statistical research/calibration | Python, NumPy, SciPy, Statsmodels, Polars, PyArrow, DuckDB, JupyterLab |
| Durable world database | PostgreSQL, self-hosted on the same initial Linux machine |
| Durable work claims / event transport | PostgreSQL job claims; NATS JetStream for committed-event fan-out |
| API/contracts | FastAPI, Pydantic, SQLAlchemy 2, psycopg 3, Alembic |
| Live client transport | WebSocket gateway, replay from PostgreSQL by event sequence |
| Initial web product shell | Next.js, React, TypeScript |
| Future court renderer | Godot 4 with GDScript as a separate observer client; reconsider if browser-only 3D is required |
| Host and deployment | Ubuntu Server LTS, Docker Compose, encrypted durable SSD/block storage |
| Operations | OpenTelemetry, Prometheus, Grafana, structured logs; backups to off-host object storage |
| Source control/CI | Git + GitHub Actions, pytest, Hypothesis, Ruff, mypy, container-based integration/load tests |

This is a coherent stack, not a requirement to build every layer before proving
the game engine. The client, renderer, and public API consume the autonomous
world; they do not start or control it.

### Current implementation versus target stack

The repository currently has the Python package, a 30-team seed, generated
schedule logic, standings aggregation, and a budget-constrained Amazon Linux
2023 EC2 starter host. PostgreSQL, NATS, the action-based engine, API,
observability, backups, and clients are not yet deployed. The technology table
is the target architecture, not an inventory of installed services.

Use lightweight DDD boundaries within the Python monolith: match rules,
competition progression, and world orchestration remain separate domains.
PostgreSQL is the durable authority, not a "DDD database." Do not install a
Redis cache until profiling demonstrates a concrete need; cache only derived,
rebuildable reads. Defer native C++/Rust work until a benchmark demonstrates a
Python bottleneck that matters to the agreed service target.

## 2. What the research implies computationally

The initial research proposes an **action-based, discrete-event model using
abstract court zones**, rather than a continuous physics model. Its math
includes:

- Derived box-score percentages: FG%, 2P%, 3P%, FT%, eFG%, TS%, AST/TO, and
  free-throw rate.
- Team Four Factors: eFG%, estimated TOV%, OREB%, and free-throw rate.
- Possession estimates, pace, offensive/defensive rating, and net rating.
- A contextual probability function for shot success, conceptually using a
  logistic function of skill, location, contest, and fatigue.
- Fatigue accumulation from load minus recovery.
- Stateful outcomes for shots, fouls, free throws, turnovers, rebounds,
  possessions, clocks, substitutions, and overtime.
- Thousands of seeded game runs for calibration and distribution testing.

These are not large linear-algebra workloads in the live match loop. Their
importance is **correct model structure, calibrated parameters, reproducible
randomness, and event/state consistency**. Batch calibration is the more
obvious place for vectorized numerical libraries. A 100-game requirement does
not, by itself, prove that the authoritative engine needs C++ or a GPU.

The live event throughput is determined by more than match count:

```text
average events/second = active games × average persisted events per game
                       / simulated game wall-clock duration in seconds
```

For detailed spatial updates, add a separate presentation rate:

```text
presentation updates/second = rendered games × updates per game per second
```

The second rate can dwarf the discrete play-by-play event rate. The first
release should persist basketball events and periodic match snapshots, not
every animation frame.

## 3. Simulation and model stack

### 3.1 Production engine: Python, custom state machine

Use CPython for the first authoritative engine, scheduler, and worker services;
lock a supported minor version after checking native-package availability.
Implement basketball as a domain-specific state machine:

```text
frozen match inputs + current state + per-match random stream
    -> choose legal action
    -> resolve action with basketball state and context
    -> apply versioned rules
    -> return ordered events + next state
```

The engine should be a package with no dependency on FastAPI, PostgreSQL, NATS,
or a graphical engine. A pure transition boundary makes rule tests, offline
batch simulation, replay, and live execution use the same basketball logic.

Do **not** make a generic simulation framework the authority for NBA rules.
SimPy is useful for exploring process/event scheduling, but a custom serializable
match state is a better fit for explicit possession, game-clock, shot-clock,
foul, and free-throw transitions plus restart snapshots. Persisted Python
generator stacks are not a substitute for an explicit restorable game state.

### 3.2 Statistical analysis and calibration

Use one Python research environment:

- **NumPy/SciPy:** numerical calculations, probability functions, optimization,
  confidence intervals, and distribution comparisons.
- **Statsmodels:** interpretable regression/GLM analysis for calibration and
  explaining parameter effects.
- **Polars + PyArrow/Parquet:** efficient tabular research datasets and
  reproducible dataset snapshots.
- **DuckDB:** local SQL analysis over Parquet and experiment outputs.
- **JupyterLab:** exploration and plots; notebooks are analysis artifacts, not
  runtime services.

Do not begin with PyTorch, JAX, a GPU, or a neural model. The research's
proposed model is interpretable and event/state-based. Add machine-learning
frameworks only if an evidence-backed model needs them and they beat a simpler,
auditable calibration method on held-out data.

Keep three concepts separate in data and reports:

1. Observed reference data and its rights/provenance.
2. Calibrated model parameters and their training/holdout versions.
3. Simulated outputs, never represented as actual NBA game results.

NBA statistics and real player/team assets require a rights decision; public
availability is not permission to redistribute. No external sports feed is a
runtime dependency.

### 3.3 Determinism and parallel simulations

Use one independent random stream per match. A match's reproducibility contract
includes the match seed, PRNG and library version, engine/model version,
ruleset version, and immutable roster/tactics snapshot.

NumPy's counter-based **Philox** generator is a candidate for independent
per-match streams. Persist its key/counter or complete generator state at
snapshots; never use one global random stream shared by worker scheduling.
Validate exact replay across process restart and the exact pinned runtime
version.

Use **bounded worker processes** for measured CPU-parallel work. Python's
`multiprocessing` can use multiple processors; `asyncio` is for I/O concurrency,
not CPU parallelism. Do not start one OS process per match. A worker can own
multiple match jobs, each with a separate deterministic state and random
stream.

## 4. Autonomous world runtime

Run the world independently of any API or graphical client:

```text
World coordinator
  -> reads persisted world schedule
  -> claims due match work
  -> assigns match IDs to bounded simulation workers
  -> consumes committed match results
  -> advances competition/bracket state

Simulation workers
  -> load immutable input + last valid snapshot
  -> advance one or more games to a bounded simulation target
  -> commit ordered events, state, statistics effects, and outbox rows

Event dispatcher
  -> publishes committed outbox records to NATS JetStream

Read/API and WebSocket gateway
  -> serves persisted projections
  -> streams events/snapshots to clients
  -> never decides a basketball outcome
```

There must be one coordinator leader. Use a PostgreSQL advisory lock or durable
lease. Claim jobs idempotently and serialize writes per match, while allowing
different games to progress independently. Apply bounded work batches so one
game cannot starve the rest.

The current project's 100+ active-game target needs a measurable service
definition: average events per game, calibrated real-world game duration, event
delivery latency, simultaneous viewers, recovery behavior after downtime, and
retention period. A benchmark must include simulation, database writes,
snapshots, broker publication, and connected subscribers.

Treat 100 active games as a **multi-world capacity benchmark**, not as 100
simultaneous fixtures in one 30-team NBA league. Schedule realism prevents a
team from playing overlapping games; load tests can instantiate independent
test worlds to prove engine and infrastructure capacity.

## 5. Persistence, database, and broker

### 5.1 PostgreSQL is the production world database

Run PostgreSQL locally on the initial host; this is **not** a managed/remote
database dependency. It is the durable source of truth for worlds, seasons,
ruleset/format versions, rosters, fixtures, frozen match inputs, event history,
snapshots, statistics projections, and standings.

This is a deliberate correction to the earlier SQLite suggestion. SQLite WAL
supports readers alongside a writer, but SQLite serializes writes. A production
design with independent game workers, event/state/stat commits, world claims,
and future API reads should use a database designed for concurrent transactions
and row-level coordination. The main reason for PostgreSQL here is not fashion:
it is the write/locking/query model of this authoritative multi-match system.
PostgreSQL's concurrency and row/advisory-locking behavior is documented in its
[concurrency](https://www.postgresql.org/docs/current/mvcc.html) and
[explicit-locking](https://www.postgresql.org/docs/current/explicit-locking.html)
chapters.

Keep common query fields in typed relational columns. Use versioned JSONB for
event-specific detail and complete snapshots, not as the whole schema. Add
unique event sequence constraints, foreign keys, and checks for impossible
structural values.

Each persisted transition should atomically commit:

```text
match event(s)
+ current match state / score / sequence
+ updated statistical projection or projection work
+ outbox publication record(s)
```

Do not publish before commit. Recovery replays from a validated snapshot and
subsequent event sequence; it must never silently initialize a missing live
match.

### 5.2 NATS JetStream for event fan-out

Use **PostgreSQL-backed jobs and leases** for simulation worker dispatch.
Workers claim each job durably and idempotently; NATS is not needed to wake or
assign a worker in the first version.

Use **NATS JetStream** to distribute committed match/world events to API or
graphical gateway consumers. It provides stored streams and at-least-once
delivery; consumers must therefore be idempotent. PostgreSQL remains
authoritative, and its outbox repairs a crash between a database commit and
broker publication.

Do not add Redis as a second queue/cache by default. Do not add Kafka/Redpanda
for 100 games without measured throughput or retention needs that justify its
additional operational footprint. If live fan-out is deferred until the client
exists, PostgreSQL alone is enough for the engine prototype; introduce
JetStream before production live delivery.

## 6. API, client, and graphical future

### 6.1 API and contracts

Use **FastAPI + Pydantic** for world status, fixture, standings, box-score,
operator, and event-stream APIs. Use **SQLAlchemy 2 + psycopg 3 + Alembic** for
relational access and versioned migrations. The API is a separate process from
CPU simulation workers, so slow clients or API load cannot stall the game
engine.

Use a WebSocket gateway for low-latency event subscriptions and future
graphical-client synchronization. Every stream event has a stable match ID and
monotonic sequence. Clients reconnect with their last sequence and recover
from persisted events; a broker message is not a permanent history source.

### 6.2 Web product shell

When the observer UI is built, use **Next.js + React + TypeScript** for the
world/competition UI, match page, tables, box scores, operator pages, and
client-side subscriptions. This choice is for the interface and is independent
of the language and process that runs the world.

### 6.3 Future court renderer

Use **Godot 4 with GDScript** as the proposed future 2D/3D court renderer if the
product needs a richer graphical match. It is a client consuming server state,
events, and presentation cues; it does not calculate the official score or
control the world clock. Godot supports web export through WebAssembly/WebGL 2,
with platform constraints; its current documentation says C# projects cannot
be exported to web. Validate browser requirements before committing to web
export.

Keep the first engine's fidelity honest: the research currently recommends
abstract zones and action events, not continuous player trajectories. A
renderer can animate the selected action and interpolate presentation motion,
but it cannot claim to display exact simulated spacing or movement unless the
server later models that state. If the intended product is instead a fully
spatial, continuous, broadcast-style simulation, that is a materially larger
second engine phase, not merely a graphics-library change.

The game server should not render 100 graphical games to video. If clients
render their own views, the server needs no GPU for the proposed abstract
simulation. Server-side rendered video would require a separately sized GPU
render farm and changes the architecture substantially.

## 7. Off-chain execution

Run the complete simulation off-chain: rules, random draws, event history,
statistics, competition progression, and persistence execute on the server and
PostgreSQL. A blockchain is not necessary to simulate basketball or serve live
events.

If a later product requirement needs tamper-evident publication, optionally
anchor a cryptographic commitment to the immutable match inputs and final
ordered event history after completion. Do not put every possession, random
draw, or clock tick on-chain; that would add latency/cost and would not replace
the authoritative match runtime.

## 8. Host, deployment, and storage

### Initial deployment shape

- Ubuntu Server LTS is the proposed baseline for a future benchmark host. The
  already-provisioned budget starter is Amazon Linux 2023 and will be retained
  for the initial development deployment.
- Docker Compose for reproducible API, coordinator, workers, PostgreSQL, NATS,
  and observability services on one host.
- PostgreSQL data on an encrypted durable SSD/block volume, never the container
  writable layer or ephemeral instance storage.
- Off-host encrypted PostgreSQL backups/WAL archive and separate immutable
  research/replay objects in an S3-compatible object store.
- Host firewall exposes only required HTTPS/API traffic; database and NATS are
  private to the host/network.
- Restart policies and host boot integration ensure the world runtime recovers
  without a browser or operator command.

Compose is appropriate for a single-host deployment; it is not high
availability. A host failure takes the services offline until restore/failover.
Document RPO/RTO and test backup restoration. If the product later needs
multi-host availability, move PostgreSQL to a replicated/managed topology and
scale workers/gateways independently.

### Benchmark host, not a capacity promise

For the first integrated **100-game load test**, provision a fixed-performance
Linux machine with **8 vCPU and 32 GiB RAM**, a fast encrypted SSD volume, and
headroom for PostgreSQL, NATS, observability, and worker processes. This is a
test baseline to measure, not a statement that 100 games will necessarily fit.
Do not use a GPU until server-side spatial simulation or video rendering is a
confirmed workload.

Measure CPU, RSS, DB transaction latency/IOPS, event commit-to-client latency,
outbox backlog, NATS disk, checkpoint/recovery time, and game-clock lag with
100 games plus an agreed surge load. Size from results and cost; re-evaluate
with continuous/spatial simulation if selected.

## 9. Development, quality, and operations tools

- Lock Python and native dependencies with `pyproject.toml` plus a committed
  lock file (for example, `uv`).
- **pytest** for deterministic unit and integration tests.
- **Hypothesis** for state-machine/property tests: score/event reconciliation,
  legal possession, five players, clocks, foul counts, and restart boundaries.
- **Ruff + mypy** for fast lint/type checks at Python boundaries.
- **Docker Compose** test environments for PostgreSQL and NATS so integration
  tests use the actual production database/broker.
- A custom deterministic multi-game benchmark and **k6** for API/WebSocket
  traffic and live-client fan-out.
- **OpenTelemetry** instrumentation; **Prometheus/Grafana** dashboards for
  world/game lag, workers, PostgreSQL, NATS, and host metrics; structured logs
  with match IDs, sequences, engine/ruleset versions.
- **GitHub Actions** for checks, container builds, integration tests, and
  migration validation. Production data migrations remain explicit operations,
  not silent startup behavior.

## 10. Why this is not "complexity for complexity's sake"

- Python is selected for the research-heavy model and rapid, testable rule
  iteration; 100 action-based matches do not justify C++ without a benchmark.
- PostgreSQL is selected for concurrent transactional game/event writes and
  world queries; SQLite's single-writer model is a poor default for this
  multi-worker production target.
- NATS JetStream is selected for committed-event fan-out; Redis and Kafka are
  not also added without a measured need.
- Next.js and Godot are client-side observers; neither owns the simulation.
- No GPU cluster, Kubernetes, external sports API, or on-chain execution is
  introduced until the product requires it.
- If continuous court simulation is chosen, profile it as a new workload and
  consider a native Rust/C++ simulation kernel then. Keep calibration,
  statistical validation, persistence, and clients outside that kernel.

## 11. Decisions that materially change this stack

1. Calibrated real-world action/stoppage pacing and downtime recovery behavior.
2. The average persisted action/event count per game and retention period.
3. Number of simultaneous viewers and acceptable commit-to-client latency.
4. Whether graphics are browser-only, desktop/mobile, or server-rendered video.
5. Whether future visuals are action animation or true server-authoritative
   spatial player/ball simulation.
6. Verified generated-schedule constraints and first competition scope.
7. Whether external hosting is one VM, multiple machines, or a specific cloud.
8. Whether any chain integration is actually required, and what it proves.
9. Whether real player/team identities and historical calibration data have
   commercial-use permission.

These must be explicit inputs to capacity planning. They should not be guessed
from the choice of programming language or the number 100 alone.

## 12. Technical references

- [Python multiprocessing](https://docs.python.org/3/library/multiprocessing.html)
- [NumPy Philox counter-based generator](https://numpy.org/doc/stable/reference/random/bit_generators/philox.html)
- [SciPy documentation](https://docs.scipy.org/doc/scipy/)
- [Statsmodels documentation](https://www.statsmodels.org/stable/index.html)
- [Polars documentation](https://docs.pola.rs/)
- [DuckDB documentation](https://duckdb.org/docs/)
- [PostgreSQL concurrency control](https://www.postgresql.org/docs/current/mvcc.html)
- [PostgreSQL explicit locking](https://www.postgresql.org/docs/current/explicit-locking.html)
- [NATS JetStream](https://docs.nats.io/concepts/jetstream)
- [FastAPI concurrency and async](https://fastapi.tiangolo.com/async/)
- [SQLAlchemy 2.0 documentation](https://docs.sqlalchemy.org/en/20/)
- [Docker Compose in production](https://docs.docker.com/compose/how-tos/production/)
- [Godot introduction and license](https://docs.godotengine.org/en/stable/about/introduction.html)
- [Godot web export constraints](https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html)
- [OpenTelemetry overview](https://opentelemetry.io/docs/what-is-opentelemetry/)
