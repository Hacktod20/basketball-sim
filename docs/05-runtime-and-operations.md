# Basketball Sim — Runtime, Machine, and Operations

**Status:** Proposed deployment and operations design  
**Purpose:** Run the world continuously and recover it safely without depending
on a browser or external sports-data provider.

## 1. Runtime processes

Start with one deployable application and a small set of supervised processes:

1. **World coordinator:** acquires leadership, reconciles persistent state,
   schedules due fixtures and competition transitions, and reports heartbeat.
2. **Match worker(s):** claim due matches and advance each from its last
   committed state.
3. **Read API / WebSocket gateway:** optional in the first engine milestone;
   when added, it reads persisted world state and streams committed events.
4. **Event outbox dispatcher / NATS JetStream:** optional until live fan-out is
   introduced; transports committed events without replacing PostgreSQL history.
5. **PostgreSQL:** durable state store and initial job-claim authority.

Run the coordinator under `systemd` or a container supervisor with restart
policy and health checks. A process restart should cause reconciliation, not
reinitialization. Do not use a browser tab, cron request, or user traffic as the
world heartbeat.

A single-machine pilot may run coordinator and workers on one host. Use
PostgreSQL advisory locking or a durable lease to prevent two leaders if
multiple app instances are started. Keep leader election and job claiming in
PostgreSQL; use NATS for event fan-out when live consumers are added.

## 2. Simulation loop and responsiveness

The coordinator does not need to busy-loop. It asks which fixtures or state
transitions are due, claims bounded work, and sleeps until the next due action
or a short reconciliation interval.

Each worker:

```text
claim match + expected sequence
  -> load snapshot and immutable inputs
  -> advance deterministic engine to a bounded simulation target
  -> commit events/state/outbox transactionally
  -> repeat until caught up or finished
```

Use bounded batches so one long match cannot monopolize a worker or delay
heartbeats. Track the gap between target simulation time and committed
simulation time. If the world falls behind, report lag explicitly and apply the
defined recovery policy. The chosen direction is real-world game timing, not
accelerated simulation: fixtures use persisted UTC tip-off times, with venue
timezones retained for local calendar rules and display. Do not silently skip
events or compress missed wall time; downtime recovery still needs an explicit
policy.

Python async I/O may help coordinate database/network operations. It does not
make CPU-bound simulation code run in parallel by itself; use separate
processes if benchmarks show CPU-bound worker contention. Keep worker
concurrency configurable.

## 3. Failure and recovery policy

### Process or host restart

- Read current world and match state from PostgreSQL.
- Reacquire the coordinator lease.
- Reconcile scheduled, live, and finished-but-incomplete work.
- Restore game state and random generator state.
- Resume from the last committed sequence.
- Ensure no final result or event is duplicated.

### Database outage

- Stop authoritative writes and do not claim readiness for world mutations.
- Keep health checks truthful: process may be alive while world is degraded.
- Retry with bounded backoff.
- Reconcile against PostgreSQL when it returns.
- Never substitute in-memory state as durable success.

### Worker crash

- Let the claim expire or release it safely.
- Another worker resumes from the latest committed sequence.
- Outbox delivery retries independently and de-duplicates.

### External data outage

No runtime dependency exists on NBA.com, FIBA, Sportradar, or other sports-data
providers. Local seed data and frozen match inputs allow games to continue.

## 4. First-machine recommendation

The initial capacity target is **at least 100 simultaneously active games**.
There is not enough workload evidence to prescribe a final instance size.
Game concurrency, event detail, simulation speed, API traffic, database
placement, and retained history all affect sizing. Benchmark the full 100-game
path before treating an instance choice as a capacity guarantee.

For the integrated **100-game benchmark**, use a fixed-performance Linux
machine around **8 vCPU and 32 GiB RAM** with fast encrypted SSD storage as a
measurement baseline. This is not a capacity guarantee. Measure the actual
Python worker, PostgreSQL, event-broker, persistence, and client-fan-out path
before deciding whether to resize. No GPU is required for abstract-zone,
action-based server simulation. See [07 — Technology stack decision](./07-technology-stack.md)
for the proposed stack and sizing assumptions.

### Always-on starter under the current budget

The first AWS host is a budget-constrained development/runtime starter, not the
100-game benchmark machine:

- `t3a.medium` (2 vCPU, 4 GiB RAM), Amazon Linux 2023 x86_64.
- 50-GiB encrypted gp3 root volume.
- Session Manager only, with no inbound security-group rules.
- A dedicated EC2 role with `AmazonSSMManagedInstanceCore` only.
- CPU credits set to `standard` to avoid surplus-credit charges; sustained CPU
  demand can be throttled.
- Git, Docker, Python 3.12, and basic command-line tools installed at boot.

At current `us-east-1` list prices, the host, disk, and public IPv4 address are
about **$35.10/month** if it runs for 730 hours. This excludes data transfer,
taxes, snapshots, and other usage; AWS budget alerts are not hard spending
caps. The host can run continuously within the requested approximate $50
budget, but 2 vCPUs do not establish or promise 100-game capacity. The action
engine, persistence path, and benchmark suite must exist before that capacity
can be measured. See
[`infra/cloudformation/basketball-sim-host.yaml`](../infra/cloudformation/basketball-sim-host.yaml).

The account had no configured CloudTrail trail in `us-east-1` when this host
was provisioned. AWS management-event history is available, but durable
trail-based auditing and Session Manager session logging are not configured;
enable and verify them before production use.

Choose the hosting provider and instance family after the workload benchmark.
For sustained CPU demand, compare fixed-performance compute options and verify
that the OS, Python runtime, database drivers, native packages, and container
images support the selected processor architecture.

### Capacity test before purchase/resize

Run deterministic benchmarks on the target machine with:

- A single game at production simulation speed.
- 100 simultaneous games at production simulation speed.
- A stress run above expected concurrency.
- Event persistence and snapshot writes enabled.
- Expected number of live subscribers or a representative event publisher.
- Database on its intended deployment topology.

Measure:

- CPU utilization and sustained CPU saturation.
- Peak and steady resident memory.
- Game simulation lag vs configured world target.
- Events committed per second and transaction latency.
- PostgreSQL connection use, query latency, disk space and I/O.
- Network egress and client update fan-out.
- Recovery/catch-up duration after a simulated outage.

Use results to size compute, storage, and database independently. Measure both
the 100-game target and a documented load above it. Add headroom based on the
actual service target, not a guessed number of matches.

### Python worker model

The engine language and the number of concurrently running games are separate
decisions. Keep each game's transition logic deterministic and independent.
Schedule games as bounded work; do not create an operating-system process for
every game by default. If profiling shows CPU-bound engine work, use a measured
number of worker processes and assign matches to them. Python threads or
`asyncio` are not a substitute for parallel CPU execution. Database writes,
checkpoint frequency, and live-event fan-out may become bottlenecks before
game-state calculations do, so include them in the concurrency test.

## 5. Database placement and storage

Run PostgreSQL on the same initial Linux host as the runtime, with a durable
encrypted SSD/block volume and tested off-host backups. This is a deliberate
single-host starting topology, not high availability. Move PostgreSQL to a
separate or managed service only if measured contention, recovery targets, or
availability requirements call for it.

For this initial topology:

- Do not expose PostgreSQL publicly.
- Use encrypted durable storage and credentials with least privilege.
- Keep backups off the application host and test restoration.
- Monitor free space, write-ahead logs, connection count, latency, and backup
  age.
- Estimate event storage from measured average event count/size, indexes,
  retention, and WAL; do not estimate from the initial JSON examples alone.

## 6. Container and host principles

- Pin runtime and dependency versions.
- Build reproducible images and keep configuration outside images.
- Run as a non-root user.
- Use a persistent volume only for data that is intentionally local; do not
  assume container storage survives replacement.
- Expose only required application traffic; keep database and internal worker
  ports private.
- Use encrypted volumes and host-level patching.
- Store secrets in a managed secret store or protected host configuration, not
  source control or command-line arguments.
- Use the hosting provider's workload identity or instance-role mechanism
  rather than embedding cloud credentials; restrict remote administration to
  authenticated, audited access.

## 7. Observability

Expose distinct health/status concepts:

- **Liveness:** process can answer.
- **Readiness:** database and required local runtime components can support
  advertised work.
- **World status:** active world/season/round, leader, active/scheduled games,
  next kickoff, game lag, heartbeat, last reconciliation, and degraded reason.

Structured logs should include world, season, fixture, match, event sequence,
worker ID, and simulation/ruleset version. Never log credentials.

Metrics to collect from the beginning:

- Coordinator heartbeat age and leadership state.
- Scheduled/live/finished fixture counts.
- Simulation lag and catch-up duration.
- Match-worker queue/claim age, failures and retries.
- Events generated/committed/published and outbox backlog.
- Database latency, connection pool use, storage and backup freshness.
- Process CPU, memory, restart count, and host disk.

Do not log every virtual clock tick. Log lifecycle changes and periodic
summaries; retain detailed match events in the event store.

## 8. Security and operational guardrails

- Production mutations require an explicit operator role.
- A simulation job cannot change ruleset or frozen inputs after kickoff.
- No public API can directly set a score or manufacture an event.
- Health/status endpoints do not reveal secrets or database connection strings.
- Use explicit database migrations; startup must not silently reset or seed a
  production world.
- Separate data backup credentials and application database credentials.
- Define retention and deletion for logs, events, and exported calibration
  datasets.

## 9. Scale-out path

Do not start with Kubernetes or a microservice fleet. Scale in this order:

1. Profile the engine and remove avoidable work.
2. Bound each worker's match batch and use multiple processes on one host.
3. Move PostgreSQL off the app host if it is contending or needs independent
   recovery.
4. Add NATS JetStream for committed-event fan-out before production live
   delivery; retain PostgreSQL as the replay source.
5. Add application hosts/worker fleet with database leases and idempotent jobs.
6. Scale gateway subscribers independently when measured fan-out warrants it.

Every scaling step must preserve single-writer semantics per match and ordered,
replayable events.
