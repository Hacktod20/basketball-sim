# Basketball Sim — Durable Data and Event Persistence

**Status:** Proposed storage design  
**Database recommendation:** PostgreSQL  
**Purpose:** Ensure the world continues across restarts and that events, scores,
statistics, and competition advancement cannot drift apart.

## 1. Source-of-truth policy

PostgreSQL is the durable authority for the world. In-memory worker state is a
working copy only.

PostgreSQL-backed job claims coordinate durable simulation work. NATS JetStream
may transport committed events to live consumers, but it is not the permanent
record of a season, fixture, match, event, result, or advancement.

Client state is a projection. A disconnected or stale client cannot mutate
authoritative simulation truth.

## 2. Proposed entities

### Configuration and seed data

- `ruleset_versions`: competition rules, effective season, source, verification
  date, configuration document.
- `competition_formats`: season-specific stage structure, standings, tiebreak,
  qualification, and stat-classification rules.
- `teams`: stable simulator team identity and permitted display data.
- `players`: stable player identity and profile; use fictional identities until
  real identity/data rights are established.
- `team_seasons` / `rosters`: team membership, eligibility, availability, and
  effective dates.
- `team_profiles` and `player_attributes`: versioned model inputs.

### World and competitions

- `worlds`: world ID, lifecycle status, world-clock policy, configuration.
- `seasons`: season number/name, competition format version, status and dates.
- `competition_groups`: Cup conference/group membership for that edition.
- `fixtures`: scheduled teams, stage, round, venue, kickoff, status.
- `competition_standings`: derived table with source-result revision/watermark.
- `bracket_slots`: qualified team references and advancement state.

### Match execution

- `matches`: one row per fixture; immutable input snapshot reference, seed,
  ruleset/engine versions, current status, score, current event sequence.
- `match_snapshots`: complete serializable state at an event sequence.
- `match_events`: append-only ordered events and typed JSON details.
- `player_match_statistics`: queryable projection from events.
- `team_match_statistics`: queryable projection from events.
- `simulation_jobs`: durable claimed work and retry state for PostgreSQL-backed
  worker dispatch.
- `event_outbox`: committed events awaiting publication.
- `world_runtime`: heartbeat, leadership lease, reconciliation watermark and
  degraded reason.

Treat listed names as a logical model, not final migration names.

## 3. Data ownership and mutability

Before a match starts, freeze its full simulation inputs:

- Home/away teams and player roster.
- Starting lineup and eligible bench.
- Player attributes and team tendencies.
- Venue/home advantage input, if modeled.
- Exact rules and competition format version.
- Engine and PRNG version.
- Match seed.

After kickoff, do not edit those rows in place. Store a match-specific immutable
snapshot or content-addressed input document. A correction creates a new
audited revision and a defined re-simulation policy; it must not silently
change a live or finished match.

Events are append-only. A projection can be rebuilt from the event stream and
the closest trusted snapshot. Derived standings and statistics are
reconstructible projections, not independent outcome authorities.

## 4. Event and state transaction

The safe write boundary for each transition is:

```text
BEGIN
  lock / compare expected match sequence
  insert event(s) with unique (match_id, sequence)
  update match score, state sequence, clock, and state version
  update or enqueue statistics projection
  insert publication outbox row(s)
COMMIT
publish committed outbox events
```

Do not publish an event before its database transaction commits. If the process
crashes after commit but before publication, an outbox dispatcher publishes it
later. If publication is retried, subscribers de-duplicate by event ID or
sequence.

For a simple first version, apply event and match-state updates in the same
transaction. If statistics are asynchronously projected later, expose their
watermark so clients/operators can see whether they are caught up.

PostgreSQL primary keys, unique constraints, foreign keys, and check
constraints can enforce many structural invariants at the database boundary;
see the [PostgreSQL constraints reference](https://www.postgresql.org/docs/current/ddl-constraints.html).

## 5. Idempotency and concurrency

Recommended constraints:

- Unique `(match_id, sequence)` for events.
- Unique `event_id`.
- Unique fixture-to-match relationship.
- Unique `(season_id, team_id)` where one standing row is expected.
- Foreign keys for teams, players, fixtures, and referenced events.
- Check constraints for nonnegative scores/clocks/counts where meaningful.

Every worker claims a match under a transaction/lease. It must compare the
expected state version or event sequence when committing. If another worker
already advanced the match, the stale worker reloads; it must not append a
conflicting transition.

Retries must be safe:

- A finished match is never simulated again from tip-off.
- A committed event sequence is never inserted a second time.
- A completed game result is immutable except for an audited correction.
- Competition advancement consumes a unique completed-result revision.
- A job retry can resume from the latest committed snapshot and sequence.

## 6. Snapshots and replay

Snapshot contents must be sufficient to continue deterministically:

- Complete match state.
- Event sequence included in the snapshot.
- Engine, ruleset, schema and random generator versions.
- PRNG state / draw cursor.
- Immutable match-input snapshot reference.
- Snapshot checksum and creation time.

Recovery:

1. Load the latest valid snapshot.
2. Load events after its sequence in ascending sequence order.
3. Replay through the same transition/accounting logic.
4. Verify the rebuilt state checksum and event sequence.
5. Reconcile to world time using the configured catch-up policy.
6. Continue processing and publish any committed-but-undelivered outbox rows.

If a snapshot fails validation, report an explicit recovery error and try the
previous valid snapshot. Do not silently initialize a fresh match.

## 7. What should be relational vs JSON

Use ordinary typed columns for:

- IDs, status, sequence, clocks, scores, period, timestamps, and versions.
- Team/player/fixture/season references.
- Commonly filtered event classifications.
- Common box-score statistics and standings values.

Use versioned JSON for:

- Event-specific details that vary by event type.
- Complete game-state snapshots.
- Immutable match-input payloads that need exact replay.
- Rule/format configuration where schema evolution is explicitly handled.

Add indexes based on actual reads: match event sequence, fixture schedule/status,
competition stage/group standings, and job status/lease. Avoid indexing every
JSON field preemptively.

## 8. Backup and restore

A durable world needs backups outside its application host. Use PostgreSQL's
documented logical/physical backup mechanisms appropriate to the deployment;
the official [backup and restore chapter](https://www.postgresql.org/docs/current/backup.html)
covers the available approaches.

Minimum operational policy:

- Encrypted backups in an independent failure domain.
- Retention and deletion policy documented.
- Backup completion monitored.
- Restore test performed before production and on a recurring schedule.
- Recovery time and recovery point targets written down.
- Match event history and immutable inputs included in backup/restore.

A volume snapshot without a restore test is not a verified recovery plan.

## 9. Data and privacy boundaries

This project does not need user betting or payment data to simulate basketball.
Do not add those systems unless separately requested and legally reviewed.

Keep secrets out of the database where possible and never include credentials in
event payloads, snapshots, logs, or analytics exports. Real-player identity,
statistics, and images require a separately resolved permission/licensing
decision.
