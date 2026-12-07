# Basketball Sim - Technology Decision Register

**Status:** Decision baseline for the architecture reset
**Scope:** Major runtime, persistence, communication and deployment choices
**Rule:** Revisit a decision only with a named milestone, measured evidence or
an explicit product/operational requirement.

## Decision 001 - Authoritative engine language

- **Decision:** CPython 3.12+ for the first persistent engine and world runtime.
- **Rationale:** Fast development and testing of domain semantics; pure package
  boundary supports later native replacement.
- **Alternatives:** C++, Rust, C#/.NET.
- **Rejected/Deferred for now:** A native rewrite before hot-path profiling.
- **Risks:** GIL/process overhead and slower CPU-heavy spatial simulation.
- **Evidence triggers:** sustained CPU saturation, missed match lag, or a
  measured hot path that no Python design can meet.

## Decision 002 - Runtime architecture

- **Decision:** Modular monolith, with match/competition/world packages and
  separate supervised worker processes only when needed.
- **Rationale:** Low deployment and state-consistency cost; the project cannot
  yet justify microservice failure domains.
- **Alternatives:** distributed microservices; compiled monolith.
- **Risks:** future scale can require native optimization or service splitting.
- **Review trigger:** benchmark proves one host or one process cannot meet
  measured throughput/availability targets.

## Decision 003 - Durable authority

- **Decision:** PostgreSQL for transactional world/match authority.
- **Rationale:** constraints, transactions, leases/jobs, indexes and backup tools
  fit the initial consistency model.
- **Alternatives:** SQLite; embedded append store; DynamoDB-class systems.
- **Rejected/Deferred for now:** Redis or object storage as authority.
- **Evidence:** PostgreSQL transaction isolation and backup documentation
  [PostgreSQL isolation](https://www.postgresql.org/docs/current/transaction-iso.html)
  [PostgreSQL backup](https://www.postgresql.org/docs/current/backup.html).

## Decision 004 - Event delivery

- **Decision:** PostgreSQL outbox first; NATS JetStream only when live
  fan-out is implemented.
- **Rationale:** committed events remain durable and replayable; the broker is
  transport, not authority.
- **Alternatives:** Kafka, RabbitMQ, Core NATS, direct WebSocket.
- **Risk:** introducing JetStream adds retention and acknowledgement operations.
- **Evidence trigger:** production/live event delivery requirement.
- **Evidence:** NATS JetStream provides durable streams and replayable at-least-
  once delivery
  [NATS JetStream](https://docs.nats.io/nats-concepts/jetstream).

## Decision 005 - Match fidelity

- **Decision:** discrete-event action simulation with abstract court regions.
- **Rationale:** explicit basketball transitions and calibration need more
  engineering priority than rendered movement or full physics.
- **Alternatives:** fixed-timestep 2D physics; full 3D physics.
- **Deferred:** external physics engine.
- **Evidence trigger:** representative tactical or collision behavior cannot be
  expressed faithfully in the region model.

## Decision 006 - Decision and AI model

- **Decision:** explicit state machine/behaviour tree plus utility or probabilistic
  action selection.
- **Rationale:** auditable, deterministic and replayable.
- **Alternatives:** LLM; neural policy; fixed finite-state only.
- **Rejected:** LLM as the authoritative basketball decision engine.
- **Evidence trigger:** statistically measured utility model fails out-of-sample
  or cannot express a needed scenario.

## Decision 007 - PRNG and determinism

- **Decision:** per-match deterministic stream; preserve key/counter or complete
  generator state in snapshots.
- **Rationale:** worker scheduling must not affect outcomes.
- **Alternatives:** OS randomness, process-global streams, pure seed replay.
- **Rejected:** seed-only replay without PRNG state for mid-match recovery.
- **Status:** prototype `random.Random` is a provisional implementation contract,
  not an irreversible cross-version format.

## Decision 008 - Scheduling model

- **Decision:** PostgreSQL-due-work queries plus a single world coordinator,
  with discrete match events and real-world pacing.
- **Rationale:** no browser or external cron is needed; transaction-backed claims
  and a known next deadline are observable.
- **Alternatives:** external cron, generic distributed scheduler, an actor
  runtime, a broker-only job queue.
- **Risk:** a central coordinator can become a bottleneck or split-brain
  without a durable leader lease.

## Decision 009 - Worker concurrency

- **Decision:** bounded jobs and measured process pools; `asyncio` for I/O only.
- **Rationale:** Python multiprocessing can use processors; `asyncio` alone does
  not make CPU-bound code parallel
  [Python multiprocessing](https://docs.python.org/3/library/multiprocessing.html).
- **Alternatives:** thread pools, actor libraries, one process per match.
- **Rejected:** thread-only CPU parallelism and one OS process per match.

## Decision 010 - Calibration stack

- **Decision:** Python with NumPy, SciPy, Statsmodels, Polars/PyArrow and DuckDB
  for offline analysis.
- **Rationale:** calibration is an exploratory numerical/statistical workload,
  separate from live match authority.
- **Alternatives:** R, Julia, PyTorch/JAX, Fortran.
- **Rejected/Deferred:** GPU and neural frameworks until a measured model
  requires them.
- **Rights requirement:** source and licence/provenance are recorded before data
  enter model inputs.

## Decision 011 - Frontend

- **Decision:** no frontend dependency for world or match execution.
- **Rationale:** browser state must remain downstream and non-authoritative.
- **Later:** Next.js/React or another web client for read projections; no
  server-side score authority in the client.
- **Status:** future technology, not a first milestone.

## Decision 012 - Host and deployment

- **Decision:** one Amazon Linux 2023 EC2 starter, private PostgreSQL and
  systemd-managed processes for initial development.
- **Rationale:** repository already provisioned a budget-constrained
  `t3a.medium`.
- **Alternatives:** local Linux; containers on EC2; split database/compute;
  managed database.
- **Risks:** burstable CPU, 4 GiB RAM and 50 GiB storage are not a capacity
  guarantee.
- **Evidence:** AWS documents T instances as burstable and EBS SSD types as
  transaction/IOPS-oriented
  [AWS burstable instances](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-performance-instances.html)
  [Amazon EBS types](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ebs-volume-types.html).
- **Deployment rule:** no replacement or irreversible reconfiguration until
  benchmark and recovery criteria pass.

## Decision 013 - Real-player identities and data

- **Decision:** fictional identities and profiles for the first engine.
- **Rationale:** avoids unverified rights assumptions and allows domain work
  without a sports-data dependency.
- **Alternatives:** licensed real data; public-data only with counsel review.
- **Rejected:** unlicensed redistribution of real names, marks, player statistics
  or official result feeds.

## Decision 014 - NBA schedule profile

- **Decision:** generated NBA-format schedule profile, not official fixtures.
- **Rationale:** autonomous and fictional results require clear data distinction.
- **Reuse:** existing 30-team seed and schedule validation.
- **Risk:** structural validation is not the same as official schedule parity.
- **Revisit:** exact calendar, opponent distribution and postseason profiles
  after edition-specific source verification.

## Decision 015 - Native engine escape hatch

- **Decision:** keep match transition contracts versioned and infrastructure-free
  so C++, Rust or .NET can replace a later implementation.
- **Rationale:** this preserves parity testing and avoids committing to native
  code before workload evidence.
- **Exit criteria:** measured bottleneck, compatibility harness, deterministic
  replay parity and full persistence benchmark.
