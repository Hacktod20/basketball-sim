# Basketball Sim — Build Sequence and Acceptance Tests

**Status:** Delivery plan; first implementation milestones in progress
**Goal:** Build proof of a persistent autonomous basketball world before
investing in a polished live interface or broad competition coverage.

## 1. Guiding rule

Build and validate the basketball model in isolation before attaching
infrastructure. A database and server can make a weak simulator persistent;
they cannot make its basketball behavior realistic.

Likewise, a statistically plausible final score does not prove that the match
was played legally. Validate rule correctness and statistical plausibility
separately.

## 2. Phase 0 — Resolve product/data decisions

Decide and record:

- Simulated-only game identity; the product must not represent generated
  results as actual NBA games.
- Schedule source: generate an NBA-format calendar rather than importing the
  official fixture list. Decide whether the first complete season includes the
  regular season alone or the NBA Cup overlay as well.
- First roster strategy: fictional teams/players, or real identity data with
  explicit permissions.
- Real-world tip-off scheduling and action/stoppage pacing; no accelerated
  game-time multiplier. Define outage recovery and world pause semantics.
- At least 100 simultaneously active game workloads across load-test worlds,
  plus initial live-viewer and event-latency targets. A single 30-team league
  cannot schedule 100 simultaneous fixtures without teams playing twice.
- Initial deployment budget and who operates the host/database.

**Exit:** agreed decision record, schedule scope, and data/branding strategy.
If rights are unknown, proceed with fictional player identities and keep
franchise display names separately configurable.

### First implementation defaults

Until a separate product decision changes them, the first engine milestone
uses the following conservative defaults:

- Fictional player profiles and fictional exhibition fixtures; no real-player
  statistics or roster feed is imported.
- Generated NBA-format schedules remain separate from the official NBA
  schedule. The already-built 30-team seed and schedule generator are a
  structural foundation, not a fully verified league calendar or licensed
  dataset.
- CPython is the authoritative engine. Rust or C++ is deferred until a
  production-equivalent benchmark identifies a hot path Python cannot meet.
- PostgreSQL is the durable source of truth. No Redis/cache is introduced
  before a measured read or latency requirement calls for one.
- NATS JetStream is introduced with live event fan-out, not as the engine's
  source of truth or a prerequisite for the pure match-engine prototype.
- The current AWS starter remains the deployment target. It is Amazon Linux
  2023, not the Ubuntu LTS proposed for a future benchmark host; do not
  reprovision the starter merely to match that proposal.
- The first match timing and rules implementation is an explicitly scoped
  prototype. It is not described as an audited, fully NBA-compliant ruleset
  or a calibrated real-world game-pacing model.

The requested approximately `$50/month` budget applies to the existing
`t3a.medium` starter baseline. Keep the first database and runtime on that host
to avoid adding another billable AWS database or compute service. Revisit
placement and cost after real workload measurements.

## 2.1 Domain-driven design boundaries

Use lightweight Domain-Driven Design (DDD) to make basketball concepts and
rules the center of the software. DDD is an approach to organizing code and
language; it is not a database product or a reason to create a microservice
for every concept.

Keep these boundaries explicit inside the Python application:

- **Match domain:** game state, player/team inputs, legal actions, rule
  resolution, ordered match events, and statistics effects.
- **Competition domain:** season formats, generated fixtures, standings,
  Cup groups, tie-breaks, and bracket advancement.
- **World domain:** persisted world clock, due work, coordinator leadership,
  and outage reconciliation.
- **Application layer:** use cases that coordinate domains and transaction
  boundaries without owning basketball rules.
- **Infrastructure adapters:** PostgreSQL repositories/migrations,
  scheduling processes, and (when needed) NATS publication.

The match domain must run without a database, broker, web framework, or
renderer. PostgreSQL stores authoritative state and supports durable job
claims; it does not determine game outcomes. A cache, if later justified,
contains rebuildable read projections only and never becomes the source of
simulation truth.

## 3. Phase 1 — Pure basketball engine prototype

Implement a Python package with no web server or database dependencies:

- Versioned NBA rules profile.
- Immutable match input snapshot.
- Deterministic random source.
- Clock/period/possession state.
- A minimal action-based offense and defense using abstract zones.
- Turnovers, fouls, shots, free throws, and rebounds.
- Expand the initial fatigue/substitution model only after basic
  possession/stat invariants work.
- Pure transition result: new state plus ordered events.
- Fast offline multi-game runner using the same transition logic as live mode.

Do not tune a detailed player attribute catalog prematurely. Start with only
attributes that are used by implemented actions.

**Exit tests:**

- Same input and seed gives identical events and final state.
- Every score comes from scoring events.
- Every missed shot resolves according to possession/rebound rules.
- Score and player/team statistics reconcile.
- At least thousands of seeded games can be run for distribution analysis.

## 4. Phase 2 — Rules and statistical calibration

Translate relevant provisions from the exact current NBA rulebook into
rule-specific tests. The [NBA Official Rulebook portal](https://official.nba.com/rulebook/)
currently links the 2026–27 rules. Cite rule number/section in test names or
fixtures so rules updates can be reviewed.

Calibrate using lawful, documented sources. Keep datasets separate:

- Calibration set for tuning.
- Holdout set for evaluation.
- Fictional seed roster if commercial player data rights are not cleared.

Compare distributions for pace, points, 2PA/3PA, shooting percentages, free
throws, turnovers, rebounds, assists, fouls, overtime, and player usage. Track
team-style differences. Avoid claiming "NBA accurate" until data rights and
out-of-sample results support that claim.

**Exit:** written model card containing data provenance, permitted use,
calibration version, expected ranges, known limitations, and evaluation
results.

## 5. Phase 3 — Durable single-game runtime

Add PostgreSQL and a supervised match worker:

- Match input snapshot is frozen before start.
- Worker claims the match durably.
- Events, state updates, and outbox records commit transactionally.
- Snapshots include all state needed to resume deterministically.
- Reconnect/catch-up reads persisted events by sequence.
- Restart reconciliation handles scheduled, live, and finished matches.

**Exit tests:**

- Kill the worker during a live match and resume without duplicate or missing
  sequence numbers.
- Kill it between database commit and event publication; outbox later
  publishes the committed event.
- Rebuild state from snapshot plus later events and compare checksums.
- Retry a finished job and verify the result is unchanged.

## 6. Phase 4 — Persistent NBA-format world and schedule

Implement a generated season calendar and NBA conference standings as
independent competition modules:

- Store the 30 franchise identities, conference/division membership, and venue
  timezones as versioned seed data.
- Generate a season's fixtures from a versioned NBA-format schedule profile;
  do not copy the official NBA fixture list.
- Validate the intended season length and opponent/home-away constraints before
  activating the schedule. The current research records 82 games per team for
  the 2026–27 NBA regular season.
- Persist UTC tip-off times and start due fixtures without a client request.
- Derive conference standings only from completed simulated results.
- Keep each game result distinct from real NBA results.

**Exit test:** generate and validate a full schedule, run a small seeded set of
games through the autonomous clock, and prove that standings update only after
completed results.

## 7. Phase 5 — NBA Cup and postseason controllers

Implement the coordinator and competition engine independently:

- Create one season-specific competition configuration.
- Seed eligible teams and group assignment locally.
- Generate Cup group fixtures and persist kickoff schedule.
- Run completed match results through standings and tie-breakers.
- Determine qualifiers and create knockout bracket slots.
- Handle quarterfinals, semifinals, championship, and season completion.
- Mark regular-season statistical classification per game according to the
  applicable Cup edition; for 2026, the Championship is excluded.

Use the official [NBA Cup 101 guide](https://www.nba.com/news/nba-cup-101) for
the chosen edition and keep configuration versioned. Do not use one year's
format to assert future-year rules.

**Exit test:** run a complete seeded Cup with no manual per-fixture enqueue,
including ties, tie-breaks, advancement, and final classification.

Add the Play-In Tournament and best-of-seven playoff series as separate
versioned competition modules after the regular-season table and Cup lifecycle
are validated.

## 8. Phase 6 — Operations and client observation

Only after the world runs without a browser:

- Add read API for world status, fixtures, standings, box scores, and event
  history.
- Add one-way live event delivery; prove client disconnect does not affect the
  runtime.
- Add operator controls for explicit pause/resume and safe maintenance if
  chosen by product.
- Add logs, metrics, backup, restore, deploy, and rollback procedures.
- Benchmark at least 100 simultaneous game workloads across independent test
  worlds and choose machine/database size from measured CPU, memory, I/O, event
  rate, and lag. Keep this distinct from the number of concurrent fixtures in
  one NBA-format season.

**Exit test:** leave all clients disconnected; confirm the server advances
fixtures. Restart the host; confirm it recovers and completes the competition
without changing completed results.

## 9. Rule correctness test catalogue

Create deterministic fixtures for at least:

- 2-point, 3-point, and free-throw scoring.
- And-one and three-point shooting foul.
- Missed shot followed by offensive rebound and 14-second reset.
- Missed shot followed by defensive rebound and possession change.
- Shot-clock expiration and 8-second/backcourt violations.
- Shooting, offensive, technical, flagrant, and team-penalty fouls.
- Fourth-quarter and overtime clock stopping behavior.
- Period expiration with shot in flight.
- Timeouts, substitutions, and disqualification.
- Tied regulation and repeated overtime.
- Live restart in the middle of a free-throw sequence.

Do not implement every rare NBA exception before the first release, but do not
silently treat an unimplemented case as a normal result. Either implement it,
reject the input/state, or clearly mark the simulation scope.

## 10. Statistical validation catalogue

Evaluate hundreds/thousands of games, not a single match. Report:

- Mean, median, standard deviation, and selected quantiles.
- Score and point-margin distributions.
- Possessions/pace and points per possession.
- Shooting volume and efficiency by region/type.
- Turnover, foul, free-throw, and rebound rates.
- Player usage and scoring distribution.
- Overtime frequency and close-game outcomes.
- Differences by team style, quality, and lineup.

Compare against lawful reference data for the exact competition/season where
possible. Use confidence intervals and holdout data. Keep the model's output
claims proportional to evidence.

## 11. Reliability and operational acceptance

- Process alive is distinct from world ready.
- No world mutation occurs without database availability.
- Only one coordinator leader is active.
- Multiple workers cannot commit conflicting transitions for the same match.
- Database backup is fresh and restore procedure has been tested.
- Outbox backlog and simulation lag are observable.
- Database/worker retries are bounded, logged, and idempotent.
- Host has no public database port.
- Off-host backup and secret handling are configured.
- Capacity test passes at the explicitly agreed concurrency with headroom.

## 12. Data/rights gate

Before public or commercial use of real NBA identities or statistics:

- Confirm rights for team/player names and images/marks.
- Confirm rights for historical data and derived calibration datasets.
- Review provider terms for storage, redistribution, derived products, and
  commercial use.
- Record provenance and licence for each seed-data field.
- Provide a fictional-data fallback if permissions are not obtained.

The NBA [Terms of Use](https://www.nba.com/termsofuse) are a primary source to
review, but legal counsel should determine the project's actual obligations.

## 13. "World is alive" definition of done

Basketball Sim is not considered an autonomous world until:

1. A persisted season and schedule exist before their games begin.
2. The runtime starts due games without a user request.
3. Game events, game state, and statistics are committed consistently.
4. The score emerges from legal scoring events.
5. Tournament standings and bracket advance from completed results.
6. No open browser is required for world progress.
7. Process/host restart resumes or reconciles work without duplicate results.
8. At least 100 concurrent games are benchmarked with the required event
   persistence and delivery path, and capacity/lag are observable.
9. Backups have been restored successfully.
10. The selected data strategy has a documented rights basis.

## 14. Research/engineering questions for later documents

- Full audit of 2026–27 NBA rulebook sections that affect the implemented
  action model.
- Current NBA Cup 2026 official tie-break and classification edge cases.
- Definition of simulator scoring/assist attribution versus official scorer
  judgment.
- Lawful data source and actual license for model calibration and seed data.
- Statistical model choice and parameter-estimation procedure.
- Exact real-time action/stoppage pacing and downtime recovery policy.
- Verified generated schedule constraints, beyond 82 games per team.
- Service-level targets for concurrent matches, event latency, RPO, and RTO.

The proposed technology stack and its workload rationale are recorded in
[07 — Technology stack decision](./07-technology-stack.md). It is a
production-oriented proposal pending agreement on the open product decisions.
