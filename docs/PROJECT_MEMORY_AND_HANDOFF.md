# Basketball Sim - Project Memory and Operational Handoff

This is the maintained operational source of truth for the current repository,
deployed implementation, infrastructure, data, calibration evidence, and
unfinished work. Read it before substantial work and append a dated handoff
entry after each substantial implementation, investigation, deployment, or
infrastructure task. Keep prior entries; do not rewrite history to make an
unfinished feature look complete.

The other documents under `docs/` preserve research, decisions, and plans.
Where their status descriptions conflict with this file, use this file for
current state and keep the older document as historical context.

## CURRENT PROJECT STATE

| Item | Verified state |
|---|---|
| Last updated | 2026-12-09T12:04:18Z. Basketball and SimSoccer temporary HTTPS domains are deployed and verified. |
| Repository | `https://github.com/Hacktod20/basketball-sim`, branch `main`; this documentation revision is at Git `HEAD` (use `git rev-parse HEAD` for its full ID). |
| Deployed code | Basketball deployment commit `1522b3f6655928dc82b6361ad1925e74860b14b1`. |
| Deployment status | EC2 `i-06cc16e0a6cdf58a6` is running in `us-east-1` with Elastic IP `34.200.24.76`. PostgreSQL, coordinator, worker@1, API, NGINX, Next.js frontend, and `certbot-renew.timer` are active. NGINX serves the temporary HTTPS names and retains the legacy host configuration. |
| Engine and ruleset | `match-spatial-0.3.0`; world ruleset label `nba-format-prototype-2026-27-v1`. This is a prototype, not a complete or rules-certified NBA engine. |
| World | The public `/api/v1/world` response at 2026-12-09T11:39:39Z reported `running`, 0 active matches, 4 completed matches, and 1,227 scheduled fixtures. |
| Infrastructure | AWS account `611491981409`, region `us-east-1`; EC2 `i-06cc16e0a6cdf58a6`, `t3a.medium`, Amazon Linux 2023.12.20261204. PostgreSQL and application processes run on this one host. |
| Current runtime clock setting | `BASKETBALL_SIM_TIME_SCALE=60` in the active services. This is accelerated relative to the intended real-world-paced world; it is not broadcast-time accurate. |
| Frontend | `frontend/` uses Next.js 16.5.1 App Router and real `/api/v1` data. The production build was rebuilt with `NEXT_PUBLIC_API_BASE_URL=https://api.basketball.muizdev.xyz`. |
| Most recently completed task | Deployed and verified Basketball's EC2 HTTPS domains and SimSoccer's temporary CloudFront domains. |
| Outstanding work | `uselog.xyz` remains on registrar `clientHold`; neither it nor the `muizdev.xyz` apex was changed. SimSoccer's domains route correctly, but its API reports `WAITING_FOR_SEASON` because there are no active leagues in PostgreSQL. |
| Exact next action | No DNS action remains for the temporary `muizdev.xyz` hostnames. If SimSoccer data should be populated, handle league/season bootstrap separately; do not seed production data as part of this domain migration. Revisit legacy aliases only after the registrar clears `uselog.xyz`'s hold. |

### Quick operational access

From an operator terminal with AWS credentials and the Session Manager plugin:

```bash
aws ssm start-session \
  --target i-06cc16e0a6cdf58a6 \
  --region us-east-1
```

On the host, use `systemctl status` and `journalctl` for the application units.
The API is loopback-only:

```bash
curl -sS http://127.0.0.1:8080/health
curl -sS http://127.0.0.1:8080/ready
curl -sS http://127.0.0.1:8080/api/world
sudo systemctl status basketball-sim-api basketball-sim-world \
  basketball-sim-worker@1 postgresql
sudo journalctl -u basketball-sim-world --since '1 hour ago' --no-pager
sudo -u postgres psql -d basketball_sim
```

Do not print `/etc/basketball-sim/world.env` or expose database credentials in
terminal output, issue text, Git, or this file. The runtime environment file
was intentionally not read during this handoff.

## Contents

- [Project intent and preserved decisions](#project-intent-and-preserved-decisions)
- [History reconstructed from Git](#history-reconstructed-from-git)
- [Current architecture and implementation status](#current-architecture-and-implementation-status)
- [Frontend interface preview](#frontend-interface-preview)
- [Runtime behavior and match engine](#runtime-behavior-and-match-engine)
- [Database and NBA data inventory](#database-and-nba-data-inventory)
- [Data provenance and rights](#data-provenance-and-rights)
- [Calibration and model performance](#calibration-and-model-performance)
- [Reliability, tests, and capacity evidence](#reliability-tests-and-capacity-evidence)
- [Infrastructure inventory](#infrastructure-inventory)
- [Deployment, operations, and recovery](#deployment-operations-and-recovery)
- [Important source files](#important-source-files)
- [Known unknowns and prioritized outstanding work](#known-unknowns-and-prioritized-outstanding-work)
- [Append-only handoff history](#append-only-handoff-history)

## Project intent and preserved decisions

Basketball Sim is intended to be an autonomous, persistent basketball world.
The server owns the world clock, fixtures, game transitions, results,
standings, and event history. A website or other client observes the world; it
does not start games, determine results, or keep the simulation alive.

The current implementation is a working prototype of that direction, not the
finished product. The world is server-owned and runs without browser traffic,
but the schedule, match rules, pacing, game behaviors, statistics, and
recovery/capacity guarantees remain incomplete.

Important decisions and constraints to retain:

- Do not replace working foundations or restart the architecture without a
  clear technical reason. The actual implementation is a Python modular
  monolith with separate domain, runtime, data, and observer modules.
- PostgreSQL is the runtime authority for this implementation. It runs locally
  on the EC2 host and is not intended to be public or managed remotely.
- DuckDB is used by the manual historical-data import/calibration tools; a
  running match does not require the remote DuckDB catalog.
- Do not make the browser, a frontend timer, an API request, cron, or an
  external scheduled HTTP call responsible for world progression.
- Do not claim that public NBA statistics or public logos are licensed for
  copying, redistribution, or commercial use. Source and rights status must
  travel with data and assets.
- Do not describe a generated roster profile as a measured fact. The 12 current
  roster profiles without observed statistical samples are explicitly low
  confidence/neutral estimates.
- Preserve Git history and older project documents. Label stale status rather
  than erasing the record of earlier decisions.
- Prefer implementation and measured verification over repeated planning.
  Report actual outcomes, sample sizes, versions, limitations, and failures;
  never claim NBA accuracy or capacity without evidence.
- The user has asked that machine/data/recovery validation use the designated
  EC2 environment, not the user's local development machine. Production
  service restarts, data changes, and disruptive tests must be authorized and
  must not be performed merely to write documentation.

### Choices considered but not currently implemented

The architecture/research documents discuss FastAPI/Pydantic, SQLAlchemy and
Alembic, Next.js/React, Godot, NATS JetStream, Docker Compose, and a future
8-vCPU/32-GiB benchmark host. These remain proposals, not the running stack.
The actual observer is Python's standard-library HTTP server, the UI is static
HTML/CSS/JavaScript, deployment is native `systemd`, and the only running
database is local PostgreSQL. Redis, NATS, Caddy, Kubernetes, GPU rendering,
blockchain execution, and automatic deployment are not present.

## History reconstructed from Git

The repository history contains the following chronological milestones. All
listed commits are on `main`; the most recent source-code commit is the deployed
`507e4cd`.

| Date (UTC) | Commit | Milestone |
|---|---|---|
| 2026-12-07 | `fc4a790` | Initialize the autonomous basketball world project and its first schedule/world scaffolding. |
| 2026-12-07 | `1533a75` | Optimize generated schedule validation. |
| 2026-12-07 | `3614fdd` | Correct schedule daily-capacity assertions. |
| 2026-12-07 | `6460981` | Resolve lint findings from remote CI. |
| 2026-12-07 | `abb5489` | Provision the budget starter EC2 host. |
| 2026-12-07 | `39112c0` | Record the autonomous-world architecture reset and baseline. |
| 2026-12-07 | `12b0301` | Add the PostgreSQL-backed checkpointed world runtime, coordinator/worker leases, event persistence, and observer API. |
| 2026-12-07 | `57d2f02` | Add fatigue-sensitive player rotation and minutes. |
| 2026-12-07 | `a848fa7` | Fix first-advance checkpoint event capture. |
| 2026-12-07 | `f971a21` | Add personal-foul tracking and foul-out substitutions. |
| 2026-12-07 | `733e3fa` | Fix project-wide strict typing and validation findings. |
| 2026-12-08 | `fdc3731` | Add the first spatial match model and record NBA-data source/rights constraints. |
| 2026-12-08 | `4ed41b9` | Add NBA-data synchronization, profiles, team assets, and observer integration. |
| 2026-12-08 | `71d2284` | Align runtime database access with local peer-auth configuration. |
| 2026-12-08 | `25faa01` | Set a writable DuckDB cache/home for the service account. |
| 2026-12-08 | `134338e` | Report persisted NBA database counts. |
| 2026-12-08 | `f6c166f` | Refresh worker heartbeats while idle. |
| 2026-12-08 | `cfca98c` | Bound player movement speed in the spatial engine. |
| 2026-12-08 | `fe0b9f9` | Add reproducible historical calibration and profile re-derivation. |
| 2026-12-08 | `14fa6de` | Improve turnover and rebound dynamics. |
| 2026-12-08 | `840cb87` | Improve drive fouls, passing, and shot calibration. |
| 2026-12-08 | `4564866` | Restore persisted spatial matches after engine upgrades. |
| 2026-12-08 | `3cec229` | Serialize runtime schema migrations. |
| 2026-12-08 | `507e4cd` | Serialize world startup and constrain deterministic match seeds to PostgreSQL `bigint`. |

The development sequence was: deterministic synthetic-match prototype and
generated NBA-format schedule; architecture reset toward an autonomous world;
checkpointed PostgreSQL runtime; fatigue/rotation and foul improvements;
spatial simulation; NBA source synchronization and assets; profile coverage;
train/validation calibration; then crash/concurrency/startup fixes. Details
below distinguish code that exists from behavior that has actually been
verified on the host.

## Current architecture and implementation status

| Area | Implemented and verified | Partial or not established |
|---|---|---|
| Autonomous world | Systemd coordinator and worker are enabled and active; world time advances independently of the observer; due fixtures are polled and claimed. | Only one worker is deployed. The current time scale is accelerated. Multiple worlds, league lifecycles, bounded downtime catch-up policy, and 100-game capacity are not proven. |
| Schedule | Deterministic generated 30-team, 1,230-fixture season; MIA-BKN completed autonomously and standings updated. | This is not the official NBA schedule. Full opponent-matrix, date/rest/travel and current NBA schedule rules are not certified. |
| Match execution | Versioned deterministic event/state engine; spatial state is persisted and resumable between possessions. | Prototype rules and outcome model omit many official rules and interactions; not calibrated to NBA accuracy. |
| Spatial state | 2D kinematic player/ball state, movement, generated spacing, screens, drives, passes, contests, rebounds, contact and shot trajectories. | Not a rigid-body or tracking-data simulation. Movement is not persisted every 100-ms tick. Injuries, full officiating, many violations and team-foul bonus rules are absent. |
| Player data | Canonical NBA player identities, imported history, current daily-roster snapshot, derived profiles and 30 team asset mappings are in PostgreSQL/repository. Current roster coverage is 526/526 profiles. | Profile ratings are estimates. Twelve current players have no observed historical statistical sample. Rights to source records and logo redistribution remain unverified. |
| Persistence | PostgreSQL transactions persist ordered events, match snapshot/state, box-score projection, result and standings updates. Unique `(match_id, sequence)` and unique `event_id` constraints exist. | No verified off-host backup/restore. No demonstrated production database restore or failover. |
| API and observer | Read-only JSON, replay and SSE routes; loopback server and the existing static observer page. The Python API serves `frontend/public/index.html` at `/`. | SSE queries PostgreSQL about once per second. The new Next.js app is separate, not wired to the API, and not deployed. No WebSocket/broker, public HTTPS endpoint, or user-facing load evidence. |
| Next.js frontend | Next.js 16.5.1 App Router; strict TypeScript; regular CSS and CSS Modules; GSAP and MUI icons installed. Games, schedule, results, standings, teams, and match-center UI routes are implemented with empty-data states and build/lint/type-check pass. | Typed frontend data collections are currently empty and are not connected to the observer API or deployed. Existing Python-served observer files and team assets are preserved. |
| Competition | Regular-season standings update from completed simulated results. | NBA Cup, Play-In, playoff series, season completion, full tiebreakers, suspensions, and multi-world competition progression are not implemented. |
| Operations | Systemd restarts services; live process/host state and one idle host reboot were checked. | No alerting/SLOs, central log setup, tested rollback, complete secrets-management review, or restore-tested backup policy. |

## Frontend interface preview

The Next.js app lives in the existing `frontend/` directory; no second frontend
directory was created. That directory had no JavaScript package manifest or
lockfile, so npm was used. The App Router now has Games (`/`), Schedule,
Results, Standings, Teams, and dynamic Match Center (`/matches/[matchId]`)
screens. Shared navigation, score cards, team marks, date/status filters,
standings, player box score, team comparisons, and play-by-play are separated
into reusable components and CSS Modules.

The existing files in `public/` were intentionally preserved. In particular,
the Python API serves `public/index.html` at its `/` route and serves its CSS,
JavaScript, and NBA assets from that directory. Removing or relocating them
would break the current observer service. The new Next app reuses repository
team-logo assets. No existing API service or production component was changed.

The interface was originally an isolated design preview backed by
`src/lib/preview-data.ts`. That mock dataset has since been removed. The current
`src/lib/basketball-data.ts` defines typed contracts and exports empty team,
game, and match-detail collections. Route designs remain in place and display
empty states rather than fabricated records. The sidebar competition selector
shows that competitions are not yet available. No API request, backend
adapter, authentication, or frontend timer has been added; the Next.js app is
still separate from the Python observer and is not deployed.

The visual structure follows the supplied score-list and match-center
references, with compact game cards and distinct detail tabs. The design omits
betting/odds controls because the simulation engine exposes no odds data.
Screen data was initially shaped around the observer. The source-verified
endpoint inventory, exact response fields, security review, data map, streaming
recommendation, and roadmap are now documented in
[`api-reference.md`](./api-reference.md),
[`api-security-review.md`](./api-security-review.md),
[`realtime-streaming-architecture.md`](./realtime-streaming-architecture.md),
[`frontend-data-integration-map.md`](./frontend-data-integration-map.md), and
[`api-implementation-roadmap.md`](./api-implementation-roadmap.md). The API
offers read-only JSON and an SSE prototype; the Next.js app remains
unintegrated. The SSE implementation polls PostgreSQL once per second per
connection and does not honor `Last-Event-ID`. It must not be treated as a
finished public streaming contract.

| Dependency | Version verified | Purpose |
|---|---:|---|
| `next` | 16.5.1 | App Router, production build and server |
| `react`, `react-dom` | 19.3.1 | Next.js rendering runtime |
| `typescript` | 6.0.3 | Strict type checking; pinned below the current Next ESLint config peer limit |
| `gsap` | 3.15.1 | Available for future animation work; not currently used by the interface |
| `@mui/material`, `@mui/icons-material` | 9.6.0 | MUI icon components used by the interface; installed by the user |
| `@emotion/react`, `@emotion/styled` | 11.14.0, 11.14.1 | MUI style-engine dependencies; installed with MUI |
| `eslint`, `eslint-config-next` | 10.16.0, 16.5.1 | Linting the Next app and configuration |

`next-env.d.ts` is generated by Next and ignored. `npm run typecheck` runs
`next typegen && tsc --noEmit` so route types exist before the TypeScript check.
The lint scope excludes `public/` because those legacy files are served by the
Python observer and are not part of the new TypeScript app. No Tailwind package,
configuration, plugin, or style was added.
An initial broad lint also reported one pre-existing unused `error` variable in
`public/app.js`; that legacy file was left unchanged and excluded from the new
app's lint scope.

The production build generates `/`, `/results`, `/schedule`, `/standings`,
`/teams`, and the dynamic `/matches/[matchId]` route. `npm run build`,
`npm run lint`, and `npm run typecheck` passed after the interface work.
Browser checks exercised the date and status filters, conference switching,
team search, match tabs, and the play-by-play shortcut at desktop and 375-pixel
mobile widths. No horizontal page overflow was observed. The existing
`frontend/public/inspo/` screenshots and the user's uncommitted MUI dependency
changes were preserved. The frontend remains undeployed.

### Optional libraries to consider later (not installed)

| Package | What it does / why it may help | Essential? | Install command |
|---|---|---|---|
| `@tanstack/react-query` | Caches, retries, and synchronizes client-side API state when interactive live data is added. | Optional; useful once client components fetch world state. | `npm install @tanstack/react-query` |
| `zod` | Runtime validation for API responses and frontend data boundaries. | Optional; recommended before relying on live API payloads. | `npm install zod` |
| `date-fns` | Date arithmetic and formatting beyond native `Intl.DateTimeFormat`. | Optional; native `Intl` is enough for simple display. | `npm install date-fns` |
| `recharts` | React charts for future team/player statistics and historical comparisons. | Optional; add only after chart requirements are defined. | `npm install recharts` |
GSAP is already installed for animation. No additional animation library is
recommended or installed.

### Live production status (2026-12-08 23:49:58 UTC)

This is a read-only snapshot of the designated EC2 deployment. AWS reported the
instance `i-06cc16e0a6cdf58a6` as running with both EC2 status checks `ok`;
Systems Manager reported it online. The deployed checkout was clean on branch
`main` at source commit `507e4cdfba2ae80cf3de75c922366b554c234a76`.

At 23:47 UTC the PostgreSQL, coordinator, worker, and API systemd units were
active; all showed `NRestarts=0`. PostgreSQL started at 22:56:55 UTC and the
three application processes at 22:58:51 UTC. The live PIDs were coordinator
3296, API 3297, and worker 3298. `/health` and `/ready` returned HTTP 200;
`/ready` reported one fresh match-worker heartbeat. The SSM process snapshot
showed zero logged-in shell users. The coordinator and worker are separate
systemd processes from the API, and the API's GET routes read state rather
than drive the simulation. The coordinator/worker journal query returned no
entries for the preceding 20 minutes; successful loop progress is evidenced
by database timestamps and heartbeats, not routine journal messages.

The database clock was sampled twice:

| Host observation | Persisted world time / `updated_at` | DB UTC | Coordinator heartbeat |
|---|---|---|---|
| 2026-12-08 23:47:41 UTC | 23:47:41.309247 UTC | 23:47:41.828972 UTC | 23:47:41.325520 UTC |
| 2026-12-08 23:49:57 UTC | 23:49:57.625072 UTC | 23:49:58.107550 UTC | 23:49:57.634070 UTC |

Across these observations, the world clock advanced 136.316 seconds in about
136 seconds of wall time; the final world timestamp lagged DB time by about
0.48 seconds. The worker heartbeat was also fresh at 23:49:55.828565 UTC.
`BASKETBALL_SIM_TIME_SCALE=60` and the 120-second lease were confirmed from
the active coordinator and worker process environments; the poll interval was
unset and uses the code default of 0.5 seconds. Two older UUID-based heartbeat
rows still say `running` but are more than a day old; they are stale records,
not additional live processes. `/ready` counts only worker heartbeats newer
than 10 seconds and reported one worker.

#### Current fixtures and recent game

The production database contained 1,230 generated `regular_season` fixtures,
all `scheduled` and all later than `world_time`; zero were claimed, running,
or overdue at the sample. Their tip-offs span 2026-12-09 00:30 UTC through
2027-08-05 00:00 UTC. On the local 2026-12-09 calendar, the next three were:

| Fixture ID | Matchup | Tip-off UTC | Status |
|---|---|---|---|
| `9190724c8fa8e57cb36e0f1dacd667a3` | MIA-BKN | 2026-12-09 00:30 | scheduled |
| `43a8e643401127416c7b03a9f87456b6` | PHI-IND | 2026-12-09 01:00 | scheduled |
| `5548d6e224d23f4e951328316b49b7a5` | NOP-WAS | 2026-12-09 01:30 | scheduled |

At the 23:49:58 UTC observation, the first game was still about 40 minutes
away. It had not been claimed, and there was no active match. Thus automatic
regular-season tip-off was not yet observed live in production during this
audit.

The only finished fixture/match was
`nba-roster-validation-2026-12-08`, season
`runtime-validation-2026-27`, stage `validation_exhibition`; it is not a
regular-season game. It was finished with BOS 106-LAL 98 in four periods.
Its match row had 2,098 events; event sequences ran 1-2,098 and all 2,098
event IDs were distinct. The final player-box-score points sum to 106 and 98;
the validation-season standings record BOS 1-0 and LAL 0-1. The fixture and
match both recorded completion at 2026-12-08 20:29:57.864878 UTC.

That record is not proof of on-time automatic tip-off: its fixture tip-off is
11:35:33.932567 UTC while its first event is 20:25:58.287322 UTC (about
8 hours 50 minutes later), and its `matches.started_at` is NULL. The fixture
schema also has no creation time, so the database cannot tell whether it was
started late or deliberately inserted as an already-due validation fixture.
The source `start_fixture` insert does not set `started_at`. Regular-season
standings remained 0-0 for all 30 teams at that sample.

#### First regular-season match follow-up (2026-12-09)

The user-provided time `2026-12-09 01:04 +01:00` is `00:04 UTC`, before the
fixture's `00:30 UTC` tip-off. At the first new production sample, PostgreSQL
time was `00:07:33.678903Z`, the persisted world clock was
`00:07:33.269319Z`, and fixture
`9190724c8fa8e57cb36e0f1dacd667a3` was still `scheduled`; its
`due_by_db_now` check was false, with no match row or events. It was not
overdue at that point.

At `00:39:41.812756Z`, after its scheduled tip-off, the same fixture and match
were both `finished`. The fixture had `completed_at=00:33:59.442621Z`; the
match had `finished_at=updated_at=00:33:59.442621Z`, period 4, and result
`{"home_points":73,"away_points":76,"periods_played":4}`. The final row's
`started_at` remains NULL. Its first event was committed at
`00:30:00.473099Z`, and its final event at `00:33:59.442621Z`.

The 2,115 event rows cover sequences 1-2,115, with 2,115 distinct event IDs
and sequences. The final snapshot, score, and event totals persisted. The
`advance_match` source path transactionally stores each possession's snapshot,
events, and box-score projection, but the live observer did not sample every
intermediate possession during this particular game. The fixture schema has
no general `updated_at` field; `completed_at` is its recorded terminal
timestamp. The match schema does have `updated_at`.

The persisted player box-score totals were:

| Team | Players | Points | FG | 3P | FT | Rebounds | Assists | Turnovers | Minutes (seconds) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BKN | 18 | 76 | 26/92 | 12/50 | 12/14 | 66 | 14 | 17 | 14,400 |
| MIA | 17 | 73 | 21/78 | 13/50 | 18/22 | 61 | 12 | 22 | 14,400 |

These points matched the match result and updated standings: BKN 1-0 with
76 PF/73 PA; MIA 0-1 with 73 PF/76 PA. This verifies autonomous completion
and standings updates for this first regular-season game.

No worker or coordinator journal entries were present from `00:25Z` onward.
At `00:39:36.945635Z`, the worker heartbeat was fresh with detail
`worker polling`; at `00:39:41.297438Z`, the coordinator heartbeat was fresh
with detail `world clock advanced`. The fixture's transient claim fields were
cleared on transition to `running`, and no claim-history table exists, so an
exact `claimed_at` is not retained. The worker code polls due fixtures, starts
them, then writes a `started <fixture_id>` heartbeat; only the final `worker
polling` heartbeat was captured. The database transition and first event after
the due time establish the autonomous start; all production inspections were
read-only, and no manual start was issued.

At the same `00:40Z` sample, the next fixture PHI-IND
(`43a8e643401127416c7b03a9f87456b6`) remained scheduled for `01:00Z`, and
NOP-WAS remained scheduled for `01:30Z`; neither was due yet. Their automatic
pickup was not verified by this sample.

#### Automation status

| Capability | Implemented | Running in production at audit | Verified evidence |
|---|---|---|---|
| World clock | Yes | Yes | Two DB samples show 136.316 seconds of advancement; fresh coordinator heartbeat. |
| Automatic fixture generation | Yes, one-time when the world has no fixtures | 1,230 rows persisted | Live DB schedule and clean deployed checkout. |
| Future fixture scheduling | Yes, full generated regular season | All 1,230 remain scheduled | Live fixture IDs/tip-offs cover 2026-12-09 to 2027-08-05. |
| Automatic tip-off | Yes in worker code | Worker active; no fixture due yet | Code path and worker heartbeat; a generated regular-season start is still unobserved live. |
| Concurrent matches | Multiple workers can claim separate rows | One worker; zero active matches | Two concurrent matches were previously exercised only in a disposable test, not production. |
| Autonomous match progression | Yes, per-possession worker loop | Worker is polling, currently idle | One validation exhibition completed; no regular-season match has started. |
| Automatic match completion | Yes | No active match | Validation exhibition reached period 4 and `finished`; final result persisted. |
| Automatic standings updates | Yes, in match-finalization transaction | Validation-season standings updated; regular-season standings 0-0 | Validation standings match its 106-98 result. |
| Automatic next-round progression | No round/playoff progression exists | No | The generated season is preloaded; there is no round-completion or next-season state machine. |
| Crash recovery | Lease/checkpoint recovery is implemented | Services are active; no active match to recover | Worker/coordinator restart tests and an idle-host reboot were previously verified; active-match host reboot was not. |
| Catch-up after downtime | Partial: overdue fixtures remain claimable; no lost-time simulation or lag policy | Not exercised during this audit | Claim queries use database `now()`; no postponement/reschedule or bounded backlog handling. |
| Continuous unattended operation | Independent systemd processes are implemented | Yes, since the current boot | World clock advanced with no frontend dependency; multi-day unattended operation is not yet demonstrated. |

## Runtime behavior and match engine

### World clock, scheduling, and workers

- World ID is `fictional-nba-world-1`; season is
  `fictional-nba-2026-27`. The `fictional-` identifiers distinguish this
  generated simulation from official NBA competitions.
- `basketball-sim-world` initializes/validates the world, owns a PostgreSQL
  advisory leader lock, updates persisted `world_time` about once per second,
  expires old leases, and refreshes the coordinator heartbeat.
- `basketball-sim-worker@1` polls for due fixtures/matches. Code defaults are
  a 0.5-second polling interval, a 120-second lease, and a worker heartbeat
  interval of 5 seconds. The active service environment confirms the 120-second
  lease and accelerated time scale; the poll interval is not explicitly set
  and therefore uses the code default.
- World initialization creates the full 1,230-game generated regular season
  only when the world has no fixtures, using a start date one day after
  initialization and a 240-day window. These are preloaded calendar fixtures,
  not rounds generated as the season progresses. No next-season, playoff, or
  round-advancement state machine exists.
- The calendar is generated from the world/season seed and an NBA-format
  82-game opponent matrix. It limits daily and rolling-week games, then chooses
  deterministic tip-off slots in the home venue's timezone (weekday evenings;
  selected weekend afternoon/evening slots). It is not the official NBA
  schedule and does not model official postponements, travel, or rescheduling.
- Fixture and match claims use PostgreSQL row locks with `FOR UPDATE SKIP
  LOCKED`. A match has one persisted claim at a time; the database uniqueness
  constraints prevent a second match for the same fixture.
- Fixture claims compare `tipoff_utc` with PostgreSQL `now()`, order by tip-off
  and ID, and claim one fixture per worker-loop iteration. A worker checks for
  due fixtures before advancing running matches. If many fixtures are overdue,
  it can start them sequentially ahead of existing match steps; there is no
  backlog cap, postponement, rescheduling, or fair-share policy.
- A new fixture freezes player/team inputs, seed, engine version, and ruleset
  in `input_snapshot`. The match seed is a SHA-256-derived fixture/season value
  bounded to signed PostgreSQL `bigint`.
- Workers call the engine for one possession at a time. Events, updated
  snapshot, sequence, scores, box-score projection, lease release, and final
  result/standings changes are written transactionally.
- The world clock follows host/PostgreSQL UTC. The active production setting
  `BASKETBALL_SIM_TIME_SCALE=60` makes match-step scheduling accelerated;
  `_next_step_delay` is `max(1 second, game seconds elapsed / time scale)`.
  This differs from the intended real-world-paced product direction and from
  the sample `world.env.example` value of 1.
- Spatial calculations use internal 100-ms ticks, but durable checkpoints are
  at possession transitions, not every 100 ms. There is no model for every
  real-world stoppage or broadcast-duration interval.
- After downtime, an expired lease becomes claimable and a due match advances
  from its last persisted state. The code does not implement a fully specified
  wall-time catch-up policy, lag cap, event-time backfill, or operator-selected
  pause/replay mode.
- Due fixtures are not skipped when late: they remain `scheduled` and an
  available worker can claim them based on database wall time. The worker unit
  requires PostgreSQL but not the coordinator, so it can process due fixtures
  during coordinator downtime; the world clock and `/ready` coordinator
  health would nevertheless be stale/degraded. On coordinator restart,
  `world_time` is set to current UTC; elapsed downtime is not simulated.

### Match engine

- The previous possession prototype is `match-prototype-0.3.0`. The active
  spatial engine is `match-spatial-0.3.0`, spatial snapshot schema 5. Restore
  paths accept selected snapshots from spatial versions 0.1.0 and 0.2.0 after
  checksum/schema checks.
- Regulation is four 12-minute periods, the prototype overtime is 5 minutes,
  and the shot clock is 24 seconds. The label
  `nba-format-prototype-2026-27-v1` does not mean all current NBA rules are
  implemented.
- Court is 94 by 50 feet. The engine moves active players toward generated
  offensive/defensive targets, attaches/carries a ball owner, simulates pass
  flight, detects pairwise player overlap/contact, creates a pick-and-roll
  setup, drives, selects receivers, estimates contests, shoots, animates a
  generated ball landing, and assigns a rebound.
- Player speed, acceleration, fatigue, shooting, handling, passing, usage,
  decision-making, steal/defense, rebounding, fouls, and lineup/fatigue state
  influence some of these choices and outcomes. These relationships are
  simplified formulas, not empirically identified causal effects.
- Events include possession/action, screen, drive/contact, attempted/completed/
  intercepted pass, turnover, shot/contest/make/miss, foul/free throw, assist,
  rebound, substitution, period, and final result events.
- Fatigue-driven substitutions and six-personal-foul disqualification are
  implemented. Non-shooting drive fouls are tracked without free throws.
- Missing/incomplete behavior includes injuries, team-foul bonus free throws,
  a complete NBA violation and timeout model, full transition/off-ball
  tactics, audited referee decisions, tracking-data-driven positions, and
  calibrated game pacing. Do not describe this as a full physics engine or
  complete NBA rulebook implementation.

### Event persistence, recovery, and observer

- Runtime schema is defined in `src/basketball_sim/runtime/database.py`.
  `match_events` has per-match ordered sequences and unique event IDs.
- Match snapshots include engine/ruleset/input identity, score, clocks,
  player statistics/fatigue/lineups, PRNG state, and spatial court/ball state.
  Checksum and schema validation reject corrupt or incompatible state rather
  than silently starting a new game.
- The API is `ThreadingHTTPServer`, not FastAPI. It serves the static page and
  `/health`, `/ready`, `/api/world`, `/api/fixtures`, `/api/matches`,
  `/api/standings`, `/api/teams`, `/api/players`, event replay, box scores, and
  SSE.
- SSE reads committed PostgreSQL events in sequence and checks for new rows
  every second. PostgreSQL, not the stream, is the permanent history.
- Source audit found no simulation-mutating HTTP route: only `GET` is
  implemented and handlers read PostgreSQL/disk. This does not make all
  responses suitable for anonymous public access. There is no API
  authentication, authorization, CORS policy, or rate limiting; `/ready`
  exposes database exception text, and several responses contain internal or
  source-derived fields. API is configured for loopback and the reviewed host
  template has no ingress rules; live account exposure was not inspected for
  this documentation task.
- Complete audit deliverables and recommended phases are linked above. SSE is
  recommended over WebSockets for the current one-way observer, but the
  current per-connection PostgreSQL polling should be replaced with a
  notification-woken event hub and durable cursor replay before frontend
  integration.
- The static observer is under `frontend/public/`; the system remains
  independent of that page being open.

## Database and NBA data inventory

### Runtime database

- Engine: PostgreSQL 15.20 on the EC2 host.
- Database: `basketball_sim`; application role: `basketball_sim`.
- Data directory: `/var/lib/pgsql/data`; `SHOW listen_addresses` returned
  `localhost`, and `ss` showed PostgreSQL only on `127.0.0.1:5432`.
- Runtime schema includes `worlds`, `teams`, `players`, `rosters`, `fixtures`,
  `matches`, `match_events`, `player_box_scores`, `standings`,
  `runtime_heartbeat`, and `schema_migrations`. `worlds` holds world clock and
  engine identity; `teams`, `players`, and `rosters` hold simulation entities
  and memberships; `fixtures` tracks the generated schedule and claims;
  `matches` stores lifecycle, scores, seeds, inputs, and resumable snapshots;
  `match_events` is the ordered event log; `player_box_scores` is the
  per-match stat projection; `standings` stores season records; and
  `runtime_heartbeat` records process health. `schema_migrations` records
  applied schema versions. NBA source tables and their roles are listed below.
- The host reported schema migration versions 3 and 4, applied at
  `2026-12-07 22:28:03Z` and `2026-12-08 10:56:47Z`. Schema setup is
  idempotent and uses advisory locking; this is not Alembic.
- Runtime tables at the last inventory: 30 teams, 526 roster rows, 1,230
  scheduled fixtures, 1 finished match, and 2,098 persisted match events.
- Production data remains on the root EBS volume. There is no verified
  production backup or restore process; see [Infrastructure inventory](#infrastructure-inventory).

### Imported NBA/source data

Direct counts were read from the live database on 2026-12-08. Season/date
coverage is source-derived and does not mean every table has identical
coverage.

| Table / asset | Current rows/files | Verified coverage or meaning |
|---|---:|---|
| `nba_players` | 4,483 | Canonical source player identities. |
| `nba_player_seasons` | 21,160 | Seasons 1997-2027 (31 season labels). |
| `nba_team_memberships` | 27,000 | Deduplicated persisted player/team/season/type rows. The successful sync-run JSON reports 42,015 for its membership count; this discrepancy is unresolved and must not be silently treated as equivalent. |
| `nba_team_seasons` | 922 | Source team-season identities/metadata; current 2027 season contains the 30 NBA teams used by the runtime. |
| `nba_rosters_daily` | 17,326 | Daily snapshots; season 2027 latest snapshot is 2026-12-07 with 526 memberships across 30 teams. |
| `nba_games` | 41,448 | Imported source schedule/game rows dated 1996-11-01 through 2027-04-11. These do not replace the generated world fixtures. |
| `nba_player_game_logs` | 848,899 | Imported player-game records dated 1996-11-01 through 2026-12-07. |
| `nba_game_events` | 19,226,983 | Imported play-by-play/action records. |
| `nba_game_rotations` | 2,380,787 | Imported player rotation records. |
| `nba_player_availability` | 1,397,882 | Imported historical player game-status and availability/injury-source records. |
| `nba_combine_measurements` | 1,503 | Measurements; source combine years span 2001-2027. |
| `nba_player_profiles` | 2,934 | Derived simulation profiles; latest `calculated_at` observed at 2026-12-08 21:01:14Z. |
| `nba_asset_manifest` | 30 | Canonical team-to-logo mapping with source URL, repository, checksum, and rights status. |
| Local team-logo files | 184 | 180 PNG and 4 SVG files across 30 team directories; all 30 primary PNG paths exist. Rights remain unresolved. |
| Runtime roster coverage | 526/526 | All latest roster memberships have a profile and required simulation attributes; 514 have observed-stat samples, 12 have zero observed-stat samples; 90 are two-way memberships. |

`nba_sync_runs` is the synchronization audit ledger, with status, source,
checkpoint, reported counts, errors, and start/finish timestamps. Its total
row count was not separately captured. The code exposes
`basketball-sim-nba-sync` for source import and roster publication and
`basketball-sim-nba-profiles` for re-deriving persisted profiles; both write
to PostgreSQL and must not be rerun against production without explicit
approval. `basketball-sim-calibrate --training-games-per-candidate 24
--validation-games 120 --output <path>` runs the read-only calibration and
writes a JSON report. These entrypoints are defined in `pyproject.toml`.

The first successful full import ran from `2026-12-08 10:59:02Z` to
`11:28:12Z`, source `llimllib-nba-duckdb`. That run recorded 532 derived
profiles; a later profile re-derivation produced the current 2,934 profiles
without re-downloading the source data. The preceding run failed because
DuckDB could not find `/home/basketball_sim`; setting a writable DuckDB home
under `/var/lib/basketball-sim/duckdb` fixed that startup problem.

Two facts require care when reusing the import history:

1. The successful run metadata says 42,015 team membership records while the
   current normalized membership table has 27,000 rows. The persisted table
   count is the direct current count. The run-field semantics or import
   discrepancy still needs investigation.
2. The latest daily snapshot is from 2026-12-07, not a live real-time roster
   feed. It is an imported snapshot, not proof of today's availability.

No player headshot or tracking-coordinate dataset is present in the current
inventory. The world schedule is generated locally; imported source schedules
and games are used for historical references/calibration, not replayed as the
simulated season's official fixtures.

### Player profile derivation and coverage

The profile derivation version is `nba-derived-profile-1.1.0`. It selects each
player's latest available regular-season statistics, optionally enriches
2026-27 season totals from BoxScoreLab, and uses the latest available combine
measurements when present. Source values, formula version, sample size,
confidence, and estimate descriptions are stored with the profile.

Examples of derivations:

- Shooting, free throws, usage, passing, handling, steals, blocks, and rebound
  attributes are mapped from corresponding source rates/percentages into
  bounded 0-100 ratings.
- Rim finishing and midrange are proxies; midrange uses overall two-point
  percentage, not shot-location data.
- Speed/acceleration/strength are estimated from combine standing reach and/or
  weight when available; otherwise neutral values carry zero physical-estimate
  confidence. They are not measured game-tracking attributes.
- Sample confidence is based on games played and capped. Profiles with no
  historical statistical sample remain low-confidence/neutral rather than
  receiving fabricated stats.

Latest membership audit: 526/526 profiles, 526/526 with required simulation
attributes, 514 with observed statistical samples, 12 without, 90 two-way
memberships, and all 30 teams represented. Every current roster slot can enter
the runtime profile loader; this does not prove that the profile ratings are
accurate.

### Sources and rights

The current import code references:

- NBA historical DuckDB catalog / upstream project:
  [llimllib/nba_data](https://github.com/llimllib/nba_data) and
  `https://basketball-data.billmill.org/nba/nba.duckdb`.
- 2026-27 BoxScoreLab player-season totals:
  `https://boxscorelab.com/downloads/2026-27-player-season-totals.csv`.
- Combine measurements from
  [ismayc/nba-season-data](https://github.com/ismayc/nba-season-data), file
  `data/combine/anthro.csv`.
- Local logo source repositories:
  [frertommy/team-logos](https://github.com/frertommy/team-logos) and
  [sportsdataverse/sdv-assets](https://github.com/sportsdataverse/sdv-assets).
  The manifest also records original ESPN CDN URLs.
- The `swar/nba_api` project is not currently used by `nba_sync.py`.

The source repositories for the NBA DuckDB data and the two logo collections
had no repository-level license found in the prior source review. The
BoxScoreLab download page stated CC BY 4.0, but the exact scope and application
to upstream NBA records have not been independently established. The logo
manifest explicitly records `owner_marks;repository_terms_unverified` for all
30 assets. Public availability is not permission. Redistribution and
commercial-use rights remain unresolved; do not claim otherwise.

## Calibration and model performance

### Method

The reproducible runner is
`src/basketball_sim/runtime/calibration.py`. It reconstructs historical
team/player-game summaries from imported logs, estimates possessions as
`FGA + 0.44 * FTA - offensive rebounds + turnovers`, and compares distributions
including mean, standard deviation, and q10/q50/q90.

- Training seasons: 2010-2019; 24,118 historical team-game rows and 252,487
  player-game rows.
- Validation seasons: 2021-2026; 14,460 historical team-game rows and 154,333
  player-game rows. Season 2020 is excluded.
- The runner fits 9 candidates from shot-probability offsets
  `-0.05, 0.05, 0.15` and three-point tendency multipliers `0.5, 0.75, 1.0`.
  It runs 24 training seeds per candidate and 120 held-out seeds for both
  baseline and selected tuning (240 simulated team-game observations per
  model).
- Candidate selection scores normalized errors in means, standard deviations,
  and q10/q50/q90 over team and player metrics. The validation period is
  separate from fitting.
- Fixed training seeds begin at `2026120800`; held-out seeds begin at
  `202612081000`. They are generated simulation seeds, not historical NBA game
  identifiers.

### Held-out result for engine 0.3.0

Selected report tuning was `shot_probability_offset=0.15` and
`three_point_tendency_multiplier=0.5`. The following table compares the
historical validation mean with the tuned-simulation mean per team-game:

| Metric | Historical mean | Simulated mean | Interpretation |
|---|---:|---:|---|
| Points | 113.54 | 113.18 | Close means; quantiles are also close: historical/simulated q10 97/96, q50 113/113, q90 130/132. |
| Possessions | 101.21 | 107.63 | Simulated mean is high and the simulated distribution is too narrow (SD 2.71 vs 5.57). |
| Offensive rating | 112.26 | 105.15 | Simulation remains low despite similar points, partly reflecting excess possessions. |
| Field-goal percentage | .4702 | .4587 | Some remaining under-shooting. |
| Three-point percentage | .3601 | .4005 | Simulated makes are too frequent. |
| Free-throw attempts | 22.36 | 21.06 | Mean is close; distribution still differs. |
| Turnovers | 13.32 | 18.01 | Materially too many turnovers. |
| Offensive rebounds | 10.63 | 7.16 | Too few offensive rebounds. |
| Defensive rebounds | 33.30 | 40.64 | Too many defensive rebounds. |
| Assists | 25.81 | 19.28 | Too few assists. |
| Fouls | 19.35 | 19.31 | Mean is close; it does not establish correct foul types/rules. |
| Player minutes | 22.62 | 25.00 | Simulated player minutes are high on average. |
| Player usage | .1035 | .1074 | Mean is close; distribution still differs. |

These are distribution summaries, not evidence that the game is NBA-accurate.
The best fitting candidate on the training objective is not proof of causal
player ratings or realistic tactical behavior. The full reports retain
standard deviations and q10/q50/q90 for the broader metric set.

The calibrated parameters in a report do **not** automatically become live
runtime defaults. `world.py` currently constructs the spatial session with
default tuning (offset 0.0, multiplier 1.0). The live engine is version 0.3.0,
but these selected report values have not been promoted into production match
inputs.

### Preserved reports and resource measurements

The full JSON reports are on the EC2 root volume under
`/var/lib/basketball-sim/calibration-reports/`:

| File | Engine | Selected parameters | Wall | User CPU | System CPU | Peak RSS |
|---|---|---|---:|---:|---:|---:|
| `calibration-20261208.json` | 0.1.0 | offset .05, 3P multiplier .75 | 1,026.95 s | 971.05 s | .444 s | 364,228 KiB |
| `calibration-20261208-engine-0.2.0.json` | 0.2.0 | offset .05, 3P multiplier .75 | 1,040.93 s | 987.64 s | .499 s | 364,036 KiB |
| `calibration-20261208-engine-0.3.0.json` | 0.3.0 | offset .15, 3P multiplier .50 | 1,111.74 s | 987.44 s | .423 s | 364,236 KiB |

These are individual calibration-process measurements, not service capacity
measurements. The report files are currently on the host only; they are not
archived in Git or a verified backup. Preserve them before any host replacement
or storage change.

## Reliability, tests, and capacity evidence

### Verification evidence

- The GitHub Actions run for deployed commit
  `507e4cdfba2ae80cf3de75c922366b554c234a76` completed successfully on
  2026-12-08 at 22:57 UTC:
  [Python CI run 48181833690](https://github.com/Hacktod20/basketball-sim/actions/runs/48181833690).
- It ran `pytest`: **30 passed in 23.12 seconds**, then `ruff check`: **all
  checks passed**. The workflow does not run mypy or connect to a PostgreSQL
  service.
- The most recent recorded project-wide `mypy src` pass predates the later
  NBA/spatial/calibration commits. Strict typing at deployed `507e4cd` is not
  established by the current CI workflow.
- This documentation task did not run code tests or alter/restart production.

### Runtime recovery tests

- A disposable reliability exercise ran 2 simultaneous matches. A worker was
  terminated during progress; the remaining/restarted worker resumed from
  persisted state. Restarting the coordinator did not stop match progress.
- Match event-row counts matched their final sequences, sequences began at 1,
  and no duplicate event IDs or multiple matches per fixture were observed in
  that two-match exercise.
- The production host was rebooted only after confirming there were no live
  production matches. The enabled services recovered and `/ready` returned
  ready afterward. This does **not** prove machine-reboot recovery while a
  production match is active.
- Deterministic snapshot/replay behavior has unit-test coverage. A
  production-scale replay comparison after a real worker/host failure has not
  been demonstrated.

### Capacity and host-resource evidence

- Concurrent match capacity tested: 2 in the disposable recovery exercise.
  Production has one `basketball-sim-worker@1` process. No saturation or
  sustained-load capacity is established.
- One observed worker interval during a reliability check was approximately
  5.5% CPU and 72.6 MB RSS. This is one short sample, not a benchmark.
- At the 2026-12-08 23:21 UTC host check: 2 vCPU; 3,847 MiB RAM, 3,250 MiB
  available; root filesystem 9.6 GiB used of 50 GiB. These are point-in-time
  readings, not per-match capacity measurements.
- The 100-concurrent-game goal is unproven. The proposed 8-vCPU/32-GiB
  benchmark host in architecture docs is a test baseline, not a capacity
  guarantee.
- Unverified at scale: sustained concurrent match throughput, DB write
  latency/IOPS, event-to-client latency, memory growth, long-term event
  retention, worker saturation/fairness, 100-game load, and backup restore
  duration.

## Infrastructure inventory

### AWS and EC2

| Attribute | Verified value |
|---|---|
| Account / region | AWS account `611491981409`, `us-east-1`. |
| CloudFormation | `basketball-sim-starter-live-v2`, status `CREATE_COMPLETE`; created 2026-12-07 16:05 UTC. |
| Instance | `i-06cc16e0a6cdf58a6`, `t3a.medium`, running; EC2 status checks `ok` at the last AWS API check. |
| Launch | 2026-12-07 16:07 UTC; AMI `ami-03131b864b200af53`. |
| OS/kernel | Amazon Linux 2023.12.20261204, x86_64; kernel `6.18.65-130.183.amzn2023.x86_64`. |
| CPU/RAM | 1 core, 2 threads (2 vCPU); AMD EPYC 7571; 3,847 MiB reported RAM; no swap. |
| CPU credits | `standard` for this T3a instance; sustained CPU may be constrained by instance baseline. |
| Root volume | `vol-05f58732ad515f60d`, encrypted 50-GiB gp3, 3,000 IOPS, 125 MiB/s, mounted as XFS root; `DeleteOnTermination=true`. |
| Filesystem at check | 9.6 GiB used, 41 GiB available, 20%; PostgreSQL data directory about 6.6 GiB. |
| Instance role | Instance profile `basketball-sim-starter-live-v2-ec2-ssm-profile`; template grants `AmazonSSMManagedInstanceCore`. |
| Metadata | IMDS endpoint enabled, IMDSv2 required, hop limit 1. |
| Monitoring | EC2 detailed monitoring disabled in the host template. |
| Durable storage | Application data and PostgreSQL are on the one root EBS volume. No separate database volume was found in the host template. |

The host is in the existing default VPC `vpc-0858a54f6b5cfe3ed`, subnet
`subnet-04008656d5ebdb31e`, in `us-east-1a`. It has a public-subnet egress
route, but its security group `sg-083d8da97756af81a` has **no ingress rules**.
The group allows all IPv4 egress. The API binds only to `127.0.0.1:8080`;
PostgreSQL binds to localhost on port 5432. SSH listens on the host but is not
allowed through the security group. Session Manager is the intended admin
path. No public API/reverse-proxy path is deployed.

### Installed host software and services

Verified versions: Python 3.12.16, Git 2.50.1, Docker CLI 25.0.14 / daemon
25.0.18, PostgreSQL server/client 15.20, Amazon SSM agent. The active virtual
environment has `psycopg` 3.3.10, DuckDB 1.5.6, and `pytz` 2026.6; system
`pip` is 23.2.1 and `jq` is 1.8.1. The Docker RPM is 25.0.18. Docker daemon
is active/enabled, but there are no running containers and `docker compose`
is not installed as a Docker subcommand. Application processes run natively
under systemd.

| Unit | State at 2026-12-08 23:21 UTC | Role |
|---|---|---|
| `postgresql.service` | active, enabled | Private local authoritative database. |
| `basketball-sim-world.service` | active, enabled | World clock/coordinator. |
| `basketball-sim-worker@1.service` | active, enabled | One independent match worker. |
| `basketball-sim-api.service` | active, enabled | Loopback observer API/static page. |
| `docker.service` | active, enabled | Installed daemon; no running app containers. |
| `amazon-ssm-agent.service` | active, enabled | Session Manager host access. |

No second match worker is enabled. No Redis, NATS, Caddy, public load
balancer, or Compose deployment was found in the active application stack.

### Directories, config, logs, network

- Deployed application checkout: `/opt/basketball-sim`.
- Protected runtime configuration: `/etc/basketball-sim/world.env`. It is
  consumed by systemd; its contents were not read or recorded.
- Persistent application files: `/var/lib/basketball-sim/`.
- DuckDB cache/home: `/var/lib/basketball-sim/duckdb/`.
- Calibration JSON: `/var/lib/basketball-sim/calibration-reports/`.
- PostgreSQL cluster: `/var/lib/pgsql/data`; active `pg_hba.conf` path
  `/var/lib/pgsql/data/pg_hba.conf`; `archive_mode=off`, `wal_level=replica`.
- Systemd unit templates in the repository:
  `infra/systemd/basketball-sim-api.service`,
  `infra/systemd/basketball-sim-world.service`, and
  `infra/systemd/basketball-sim-worker@.service`.
- App stdout/stderr is managed by the systemd journal; use `journalctl -u
  <unit>`. No application log shipping/CloudWatch agent configuration was
  found in the reviewed stack. Session Manager transcript logging settings
  were not verified.
- The AWS Backup plan/vault/EC2-job lists and snapshots for the attached root
  volume were empty in `us-east-1` at inspection. No local backup/archive
  timer was found; PostgreSQL WAL archiving is off. Other AWS regions, S3
  objects, manual exports, and organization-level backup tooling were not
  exhaustively inspected. **Do not conclude that a restorable backup exists.**
- Root EBS is encrypted but marked delete-on-termination. No restore from
  backup or EBS snapshot has been tested. Treat unexpected instance
  termination as a data-loss risk until off-host backups and restore tests are
  in place.

## Deployment, operations, and recovery

### Source and deployment

- Repository remote: `https://github.com/Hacktod20/basketball-sim.git`.
- Source branch: `main`. The deployed checkout at `/opt/basketball-sim` was
  verified at `507e4cdfba2ae80cf3de75c922366b554c234a76`, clean, with the same
  origin URL.
- Deployment is manual through the existing Git checkout and Systems Manager;
  `.github/workflows/ci.yml` runs tests and Ruff only. It does not deploy.
- No deploy script or full historical command transcript was found. The
  verified deployment shape is a Git checkout under `/opt/basketball-sim`,
  native systemd services, and operator access by Session Manager; treat the
  exact source-update/install sequence as unverified. Do not improvise a
  production update before checking backup coverage, persisted engine
  compatibility, service ownership, and an authorized maintenance window.
- A root-run `git -C /opt/basketball-sim` check encountered Git's
  `dubious ownership` protection. The check was performed read-only with a
  command-scoped `safe.directory` setting; no global Git trust setting was
  changed. Confirm the checkout owner before future pull/install commands.
- `infra/cloudformation/basketball-sim-host.yaml` provisions the starter host,
  role/profile, no-ingress security group, encrypted root disk, IMDSv2, and
  bootstrap tools. The running app is installed natively; Docker Compose is
  not the active deployment path.
- No tested automatic rollback or schema-downgrade procedure exists. Schema
  migrations are applied idempotently at startup and serialized, but old
  database snapshots may not be readable by future code without a supported
  restore path.

### Normal operations

1. Connect by Session Manager; do not open public PostgreSQL or SSH ingress.
2. Check `systemctl status` for the coordinator, the active worker, API, and
   PostgreSQL. Read journal logs when a unit is degraded or restarting.
3. Check `/health`, `/ready`, and `/api/world` locally. `/health` is process
   liveness; `/ready` additionally needs a fresh coordinator and worker
   heartbeat.
4. Inspect match/fixture state in PostgreSQL before restarting the worker or
   coordinator. Do not run sample SQL from the generic runtime guide against
   production; it mutates fixture tip-off state.
5. Before updating code, verify backup/restore coverage and ensure the new
   code can restore the currently persisted engine/snapshot versions. After
   updating, confirm services active and `/ready` healthy.
6. Use explicit `systemctl restart/stop` only for an authorized maintenance
   task. No production service was restarted for this document.

The generic service names and health endpoints are in
[`docs/12-runtime-setup.md`](./12-runtime-setup.md). This handoff is authoritative
for what is deployed and which sample setup instructions are safe/current.

### Known runtime recovery coverage

- Confirmed on production-like host: worker process termination while two
  disposable matches advanced; coordinator restart; duplicate-event/fixture
  checks; idle machine reboot with services recovering.
- Not confirmed: active-match host reboot, actual database restore, lost EBS
  recovery, corrupted snapshot fallback, prolonged network/database outage,
  safe rollback across data migrations, or cross-region disaster recovery.
- Do not change production fixtures or database rows to simulate failure.
  Reproduce in a disposable database/world after a restorable backup exists.

## Important source files

| Path | Responsibility |
|---|---|
| `src/basketball_sim/domain/match.py` | Core match/player/team/event types, possession prototype, fatigue/fouls, checkpoints, checksums and PRNG restoration. |
| `src/basketball_sim/domain/spatial.py` | Versioned 94x50-foot, 100-ms-tick kinematic engine; player/ball movement and possession behaviors. |
| `src/basketball_sim/schedule.py` | Deterministic generated regular-season schedule and validation. |
| `src/basketball_sim/league.py` | 30-team franchise seed data and competition identity. |
| `src/basketball_sim/data/fictional_seed.py` | Deterministic fallback exhibition profiles; not actual player data. |
| `src/basketball_sim/runtime/world.py` | World initialization, profile loading, schedule creation, advisory leadership, leases, match lifecycle, persistence and worker/coordinator loops. |
| `src/basketball_sim/runtime/database.py` | PostgreSQL runtime and NBA schema, idempotent schema setup, advisory migration lock and connection configuration. |
| `src/basketball_sim/runtime/nba_sync.py` | Remote DuckDB/CSV ingestion, player-profile derivation, roster publication, logo manifest and profile refresh command. |
| `src/basketball_sim/runtime/calibration.py` | Historical train/validation queries, candidate tuning, distributions and resource reports. |
| `src/basketball_sim/runtime/server.py` | Standard-library HTTP observer, readiness, JSON routes, static file serving, event replay and one-second-polling SSE. |
| `frontend/public/` | Static browser observer, CSS/JS and NBA logo files. |
| `frontend/public/nba/logo-manifest.json` | 30-team mapping, original/source URLs, checksums and explicit unverified rights status. |
| `infra/cloudformation/basketball-sim-host.yaml` | EC2 starter infrastructure definition. |
| `infra/systemd/` | Native app service templates and non-secret environment example. |
| `tests/` | Schedule, standings, match engine, spatial engine, NBA profile/assets, and runtime-recovery unit tests. |
| `.github/workflows/ci.yml` | GitHub Actions test and Ruff workflow; no deployment and no mypy step. |
| `docs/01.md`-`docs/12-runtime-setup.md` | Historical research, architecture decisions, design proposals, status and operator material. |

## Known unknowns and prioritized outstanding work

1. **Backup and recovery:** create encrypted off-host backups for PostgreSQL,
   set retention/restore objectives, restore into a disposable database, and
   verify representative counts and migration compatibility. Determine whether
   S3, AWS Backup, or another approved target is intended before provisioning.
2. **Live-match restart:** after a verified restore path exists, test worker
   termination, coordinator restart, and host reboot with an active match in
   a disposable world. Verify exactly-once event IDs/sequences, score/box-score
   reconciliation, deterministic replay, and world-clock behavior.
3. **Calibration gaps:** investigate excess possessions/turnovers/defensive
   rebounds and low assists/offensive rebounds; improve the model with focused
   tests, rerun the same training/held-out process, and do not deploy report
   parameters automatically.
4. **Pacing:** reconcile the deployed `TIME_SCALE=60` with the product's
   intended real-world pacing and define stoppage/intermission/downtime rules.
   Do not switch production pacing without checking active matches and
   explicit deployment approval.
5. **Data accounting:** reconcile the successful sync-run membership count
   (42,015) with the live normalized membership table (27,000), and make
   reports distinguish source candidates, inserted/upserted records, and
   final persisted rows.
6. **Rights:** document acceptable use, retention, redistribution, and
   commercial-use status for the NBA catalog, BoxScoreLab data, combine
   source, and logo repositories before sharing or commercializing imported
   assets/records.
7. **Engine completeness:** implement/version team foul bonus, injuries,
   violations, timeouts, availability behavior, team strategy and competition
   progression; validate each against the cited rulebook edition.
8. **Operational scale:** add reproducible full-path load tests and measure
   concurrency, DB latency, event volume, CPU/RSS and recovery time. Current
   evidence is 2 simultaneous matches, not 100.
9. **Observability/deployment:** decide whether to add central logs/metrics,
   TLS reverse proxy, deployment automation, and stronger rollback only after
   the operational requirements and access model are explicit.

### Information not verified

- Rights to redistribute or commercially use the NBA-derived data and logo
  images.
- Off-host backup objects or plans outside the inspected `us-east-1` AWS
  Backup/snapshot scope; S3 and other regions were not exhaustively inventoried.
- AWS account-wide Session Manager transcript logging, CloudTrail retention,
  and organization policies.
- Exact secret-bearing runtime environment values; intentionally not read.
- Full PostgreSQL authentication/pg_hba policy beyond loopback bind and the
  active configuration file path.
- More than two concurrent matches, sustained capacity, and active-match
  machine reboot recovery.
- Production-wide score/stat/event consistency beyond the single finished
  validation exhibition and targeted reliability exercise.
- A naturally due generated regular-season fixture starting and finishing
  unattended in production; the next scheduled fixture had not reached its
  tip-off at the last live sample.
- The exact creation/start time of the finished validation exhibition:
  `matches.started_at` is NULL and fixtures have no creation timestamp.
- Multi-day unattended operation or the duration required to clear an overdue
  fixture backlog.
- Whether a formal release/build artifact or managed restore workflow exists;
  no such process was found in the repository/host paths reviewed.

## Append-only handoff history

### 2026-12-09 - Deploy temporary Basketball HTTPS domains

- **Task:** Continue the temporary-domain migration after `uselog.xyz` entered
  registrar `clientHold`, without changing that domain or the root
  `muizdev.xyz` configuration.
- **Implementation:** Production checkout `/opt/basketball-sim` is at commit
  `1522b3f6655928dc82b6361ad1925e74860b14b1`. Installed the exact-origin CORS
  allowlist for `https://basketball.muizdev.xyz` and the existing
  `https://basketball.uselog.xyz` origin. Built the Next.js frontend with
  `NEXT_PUBLIC_API_BASE_URL=https://api.basketball.muizdev.xyz`, installed the
  updated Python API package, and deployed the NGINX configuration from
  `infra/nginx/basketball-sim.conf`. No schema migration or world-state
  mutation was performed.
- **Production routing:** `https://basketball.muizdev.xyz` routes through
  NGINX to `127.0.0.1:3000`; `https://api.basketball.muizdev.xyz` routes to
  `127.0.0.1:8080`. Both names resolve to Elastic IP `34.200.24.76`. The
  Let's Encrypt certificate covers both names and expires 2027-03-09.
  `certbot-renew.timer` is enabled and active. Application ports remain
  loopback-bound.
- **DNS records verified:** `A basketball.muizdev.xyz -> 34.200.24.76` and
  `A api.basketball.muizdev.xyz -> 34.200.24.76`. No public AAAA records were
  added. No `uselog.xyz` or apex `muizdev.xyz` records were changed.
- **Verification:** NGINX configuration test passed; internal API readiness
  returned HTTP 200; public frontend and `/api/v1/world` returned HTTP 200;
  CORS preflight returned HTTP 204 with the exact temporary frontend origin.
  Public TLS verified with Let's Encrypt. Browser checks loaded the world
  overview/activity feed, schedule, results, standings, teams, a team profile,
  a player profile, and a completed match from production data. The world
  activity stream showed `Live`. A completed-match replay from sequence 0
  returned persisted events beginning in sequence order (1-8).
- **Limits:** The production world reported 0 active matches during verification,
  so live score/clock changes during an active match were not observed in the
  browser. The browser opened the shared event stream but no new event was
  generated during the short observation window. No sustained load test was
  run as part of this domain switch.
- **Backup and rollback:** Before switching NGINX and environment settings,
  saved the prior host configs under
  `/var/backups/basketball-sim/domain-migration-20261209T113119Z`. To roll
  back, restore the saved `basketball-sim.conf` and `world.env`, restore the
  prior source revision `4da8b32`, reinstall the package, rebuild the frontend
  with its prior API URL, and restart only the API/frontend and NGINX services.
  The world coordinator and match worker remained active throughout deployment.
- **SimSoccer continuation, completed:** The production database and config
  were backed up to `/var/backups/simsoccer/domain-migration-20261209T114252Z`;
  the match table had no rows at the pre-change check. After the user added
  the DNS-01 challenge and explicitly approved the prepared change set,
  Certbot issued the origin certificate (valid through 2027-03-09), and
  CloudFront distribution `EW2FWZLUM3XZE` deployed at
  `d27264f8ctfoit.cloudfront.net`. SimSoccer source commit
  `a0366fdf442fbc4360c0a29fe9e6db1a134e88db` is deployed. The CNAME records
  `simsoccer.muizdev.xyz` and `api.simsoccer.muizdev.xyz` both point to that
  distribution; `origin.simsoccer.muizdev.xyz` remains an A record to
  `16.16.22.41`. Authoritative nameservers and public resolvers returned the
  expected CNAMEs. The site and API return valid HTTPS responses; API health
  returned HTTP 200, CORS preflight returned HTTP 204 with the exact site
  origin, and the browser loaded the site and received HTTP 200 from
  `/api/world/overview`. CloudFront's target supplies A and AAAA answers; no
  explicit AAAA records were added. IPv6 reachability was not independently
  tested because this verification environment has no outbound IPv6 route.
  Production service logs show PostgreSQL and Redis checks passed, existing
  migrations applied, and the supervised API, coordinator, and worker
  started. The world overview reports `WAITING_FOR_SEASON`, with
  `degradedReason: "No active leagues found in PostgreSQL."`; no league or
  season was seeded. The temporary domain migration did not change `uselog.xyz`
  or the `muizdev.xyz` apex.

### 2026-12-09 - Deploy live API platform and frontend foundation

- **Task:** Add the versioned public API, PostgreSQL-notification-backed match
  and world SSE distribution, frontend data integration, NGINX routing,
  Elastic IP, package installation, HTTPS preparation, and production
  deployment.
- **Implementation:** Commit `8c43399da80a064d9e527e630f730e9d8dea135a` adds
  `/api/v1` DTO routes for world, seasons, fixtures, matches, standings,
  teams, players, box scores, event replay, and world activity. Match and world
  SSE accept `Last-Event-ID`/`after`, replay durable rows, send keepalives,
  enforce process-level connection budgets and bounded queues, and redact
  internal event details. Worker transactions emit PostgreSQL notifications
  after persistent match-event writes. The Next.js frontend now loads real
  world, schedule, standings, team, player, match, box-score, play-by-play,
  and activity data. Historical NBA season rows are explicitly marked as
  historical source data.
- **Production network:** Elastic IP `34.200.24.76`; AWS security-group ingress
  TCP 80 and 443 only. PostgreSQL remains on loopback and SSH is not public.
  NGINX routes `basketball.uselog.xyz` to `127.0.0.1:3000` and
  `api.basketball.uselog.xyz` to `127.0.0.1:8080`, with SSE buffering disabled
  and long stream timeouts. The frontend systemd unit and NGINX are enabled;
  the API service was restarted after the schema migration.
- **DNS requirement:** `Type=A, Name=basketball, Value=34.200.24.76, Purpose=frontend`.
  `Type=A, Name=api.basketball, Value=34.200.24.76, Purpose=API and SSE`.
  No IPv6 or CNAME is configured. The zone currently has a registrar `client
  hold`, and both requested hostnames were not resolving during deployment.
  Removing the hold and publishing these A records is the remaining external
  action. Do not add SSH or PostgreSQL DNS records.
- **Verified locally:** Python tests passed 34/34, focused public API tests
  passed 7/7, Ruff and strict mypy passed, frontend lint/typecheck passed, and
  the Next.js production build completed. A logical 447 MiB PostgreSQL backup
  was created and pg_restore archive validation passed:
  `basketball_sim-before-api-v1-20261209T0825Z.dump`.
  Migration `schema-migration-ok` completed after source pull. `/ready` reports
  ready with one worker and the shared event listener connected.
  `/api/v1/world`, season standings, teams, NGINX host routing, CORS
  preflight, replayed match events, match SSE, and world SSE were verified.
  One current match stream sample returned no bytes before the 4-second idle
  timeout because it was already at the current sequence; reconnect and replay
  behavior is covered by the durable replay test and source implementation.
- **Load test status:** A bounded 20-client concurrent SSE attempt was run
  locally against the completed match stream; clients were each limited to
  2 seconds. Twenty connections were attempted and four remained open at the
  1-second post-run sample, reflecting normal 2-second disconnect timing
  rather than sustained 20-stream capacity. Memory was 602 MiB used, 473 MiB
  free, and 2823 MiB available. `/ready` remained ready after the run. No
  sustained viewer-capacity claim is made. The implementation also includes
  bounded subscriber queues and process-wide/per-IP connection limits.
- **HTTPS status:** Certificates are not issued yet because DNS is externally
  blocked and no public hostname currently resolves. Certbot timer/package
  are installed. Once the A records propagate, issue certificates on the host
  for both names and enable automatic renewal.
- **Rollback:** Stop or restart the API/frontend units to previous service
  state, or restore source to the prior deployed commit
  `507e4cdfba2ae80cf3de75c922366b554c234a76`. The logical DB backup can restore
  the pre-migration database under maintenance; do not restore over an active
  world without stopping coordinator/workers first.

### 2026-12-08 - Reconstruct and publish permanent project memory

- **Task:** Reconstruct the project, deployment, imported data, calibration,
  reliability tests, and outstanding work; create the permanent handoff
  document and commit/push it without changing production.
- **Completion timestamp:** 2026-12-08T23:38:43Z; live host details were read
  through 23:21:37Z, and installed application dependency versions were
  checked at 23:34 UTC.
- **Implementation:** Added this source-of-truth handoff and updated the
  documentation index, the historical status label, the NBA plan status, and
  the runtime operator guide. Source/runtime implementation was not changed.
- **Git status:** Branch `main`; deployed implementation baseline
  `507e4cdfba2ae80cf3de75c922366b554c234a76`; the documentation-only
  revision at Git `HEAD` was pushed to `origin/main`. Final verification
  confirmed matching local/remote commit IDs, zero ahead/behind, and a clean
  working tree. Use `git rev-parse HEAD` for the full handoff commit ID. No
  application code was deployed.
- **Infrastructure:** Read-only verification only. No service restart,
  infrastructure change, production data mutation, or secret read.
- **Verification:** EC2/SSM checked current systemd services, API readiness,
  loopback binds, database/schema/table counts, roster coverage, imported
  data dates, report files, and system resources. AWS APIs checked instance,
  EBS encryption, security group, CloudFormation, and backup/snapshot state
  in `us-east-1`. GitHub Actions for source commit `507e4cd` passed 30 tests
  and Ruff.
- **Outcome:** The deployed engine is version 0.3.0, the runtime is live and
  healthy, all 526 current roster slots have simulation profiles, and the
  held-out calibration/reliability limitations are recorded with evidence.
- **Outstanding issues:** No verified backup/restore; calibration still has
  material statistical gaps; production uses accelerated time scale 60;
  membership-count discrepancy and source rights are unresolved; active-match
  host reboot and 100-game capacity are unverified.
- **Next action:** Establish and restore-test an encrypted off-host PostgreSQL
  backup in a disposable database before further disruptive recovery tests.

### 2026-12-08 - Live world and autonomous runtime status audit

- **Task:** Establish what the live world, scheduler, worker, fixtures, and
  completed match are doing now; distinguish production evidence from code
  paths and earlier disposable tests.
- **Completion timestamp:** 2026-12-08T23:57:58Z; live DB/service samples were
  taken through 23:49:58Z.
- **Implementation:** Documentation-only update. Added the current EC2/runtime
  snapshot, exact clock observations, fixture and match records, capability
  status table, scheduling/backlog behavior, recovery boundaries, and next
  action. No source code or production data was changed.
- **Git status:** Branch `main`; live application checkout remains clean at
  source commit `507e4cdfba2ae80cf3de75c922366b554c234a76`. This handoff
  revision is at Git `HEAD`, pushed to `origin/main`; final verification
  confirmed matching refs, zero ahead/behind, and a clean worktree. No code
  was deployed.
- **Infrastructure:** EC2 `i-06cc16e0a6cdf58a6` was running with both status
  checks `ok`; SSM was online. PostgreSQL, world coordinator, worker@1, and
  API were active with zero systemd restarts. All inspections used read-only
  SSM commands and SELECT queries; no service was interrupted. The AWS MCP
  client did not initialize, so AWS CLI/SSM was used. The AWS CLI caller
  resolved to the account-root ARN; routine future operations should use a
  least-privilege operator identity.
- **Verification:** Two DB snapshots showed `world_time` advance from
  23:47:41.309247Z to 23:49:57.625072Z, with fresh coordinator and worker
  heartbeats. `/health` and `/ready` returned 200; `/ready` reported one
  worker. PostgreSQL contained 1,230 scheduled, future regular-season
  fixtures, zero active matches, and one finished validation exhibition.
  The exhibition has 2,098 unique ordered events, a persisted 106-98 result,
  matching box-score point totals, and corresponding validation-season
  standings. Its `started_at` is NULL; it is not evidence of a regular-season
  automatic tip-off.
- **Outcome:** The world clock is alive and advancing independently; the
  deployed runtime is currently waiting between scheduled games. The first
  regular-season fixture is `9190724c8fa8e57cb36e0f1dacd667a3`
  (MIA-BKN, 2026-12-09 00:30Z). Automatic production start/completion of a
  generated regular-season game remains unverified. Only one worker is
  deployed; the prior two-match concurrency check was disposable, not
  production.
- **Outstanding issues:** No round/postseason/next-season progression;
  no postponement or backlog policy; due fixtures are prioritized ahead of
  existing match steps; `matches.started_at` is never populated by the current
  start path; no active-match host-reboot test or multi-day unattended run.
- **Next action:** Observe the first fixture at its natural tip-off without
  manual intervention. Verify it is claimed, starts, emits events, finishes,
  updates box scores/standings, and marks its fixture finished. Then implement
  and test lifecycle observability and fair due-work/backlog handling in a
  disposable environment before enabling additional production workers.

### 2026-12-09 - First regular-season match production verification

- **Task:** Verify whether MIA-BKN fixture
  `9190724c8fa8e57cb36e0f1dacd667a3` started and completed autonomously after
  its scheduled 00:30 UTC tip-off, without manual starts or production writes.
- **Completion timestamp:** 2026-12-09T00:57:56Z; the final match/database
  snapshot was taken at 00:40:27Z.
- **Implementation:** Documentation-only update. Preserved the prior
  2026-12-08 runtime audit and added the actual due-time comparison, completed
  match timestamps, event integrity, box-score totals, standings, log and
  heartbeat observations, and the next fixture's then-future status.
- **Git status:** Branch `main`; this entry is included in the commit pushed
  to `origin/main` with the frontend foundation. The deployed application
  source remains
  `507e4cdfba2ae80cf3de75c922366b554c234a76`.
- **Infrastructure:** Read-only SSM commands and PostgreSQL `SELECT`s only.
  No match, fixture, database, service, or production monitor was modified or
  stopped.
- **Verification:** At 00:07:33.678903Z, database time was before tip-off and
  the MIA-BKN fixture was `scheduled`, with no match or events. At
  00:39:41.812756Z, the fixture and match were `finished`, 76-73 BKN, period
  4. Completion was 00:33:59.442621Z; the first event was at
  00:30:00.473099Z. The match had 2,115 ordered events with unique IDs and
  sequences. Box-score points and 1-0/0-1 standings matched the result.
  Worker and coordinator heartbeats were fresh; journals contained no entries
  from 00:25Z onward.
- **Outcome:** The first regular-season production fixture started and
  completed without manual intervention, and standings were updated. The
  `started_at` field remains NULL because the start insert does not set it.
  Claim timestamps are transient and no claim-history record exists.
- **Outstanding issues:** The next PHI-IND fixture was scheduled for 01:00Z
  and not yet due at the final sample; its autonomous pickup is not established
  here. Active-match recovery, multi-day unattended operation, and automatic
  competition-round progression remain unverified or unimplemented.
- **Next action:** Verify PHI-IND at its natural tip-off, then add a persisted
  match start timestamp and improve lifecycle observability without changing
  production data.

### 2026-12-09 - Minimal Next.js frontend foundation

- **Task:** Set up the existing `frontend/` directory with a strict TypeScript
  Next.js App Router foundation and GSAP, leaving the page blank and white.
- **Completion timestamp:** 2026-12-09T00:57:56Z.
- **Implementation:** Added the `frontend/package.json` manifest and lockfile,
  Next App Router layout/page, global reset and CSS Module, strict TypeScript
  configuration, ESLint flat config, and frontend-local generated-file
  ignores. Installed Next.js 16.5.1, React 19.3.1, TypeScript 6.0.3, GSAP
  3.15.1, ESLint 10.16.0, and `eslint-config-next` 16.5.1. Next generated
  `AGENTS.md`; `next-env.d.ts` is ignored and generated by Next.
- **Git status:** Branch `main`; frontend implementation commit
  `bfb1cd06e1fbde2fbf7ffef66b9a89975614c68a` is pushed to `origin/main`. This
  handoff correction is a follow-up documentation-only change on `main`. The
  deployed application remains at source commit
  `507e4cdfba2ae80cf3de75c922366b554c234a76`; the Next app is not deployed.
- **Infrastructure:** No production services, APIs, simulation code, database,
  or current read-only production monitor were changed or stopped. The new
  Next app has no API integration. The existing public HTML/CSS/JavaScript
  observer and NBA assets remain in place because the Python API serves them.
- **Verification:** `npm run build` passed and generated only static `/` and
  `/_not-found` routes; the generated root HTML contains an empty `<main>`.
  `npm run lint` and `npm run typecheck` passed. `next typegen` runs before
  TypeScript checking. The GSAP import resolved and exposed `gsap.to`; checks
  found no Tailwind packages or configuration. `npm ls --depth=0` resolved all
dependencies and npm reported zero vulnerabilities. The initial broad lint
found one existing unused `error` binding in `public/app.js`; the final
Next-app lint excludes `public/`, and the legacy file was not changed.
- **Outcome:** The Next.js root is a clean white canvas with a root layout,
  App Router page, global CSS reset, and CSS Module. No dashboard, navigation,
  mock data, or production API integration was created.
- **Outstanding issues:** No product UI or API client exists by design.
  `frontend/public/` still contains the separate legacy static observer, which
  remains necessary for the Python API's `/` route.
- **Next action:** Keep this foundation unchanged until a separate product-UI
  task defines the observer experience and data/API boundaries. Consider the
  optional packages listed under Frontend foundation only when those needs are
  approved.

### 2026-12-09 - Multi-screen basketball interface preview

- **Task:** Build a complete first-pass Basketball Sim frontend from the
  supplied score and match-center references while keeping the UI uncluttered
  and clearly separate from live production data.
- **Completion timestamp:** 2026-12-09T01:32:28Z.
- **Implementation:** Replaced the blank Next.js root with Games, Schedule,
  Results, Standings, Teams, and dynamic Match Center screens. Added reusable
  navigation, game/fixture lists, team marks, standings, match tabs, box-score
  and team-stat views, and play-by-play. The UI uses existing MUI icons and
  local team logo assets. Existing `src/lib/preview-data.ts` provides
  illustrative content, visibly labeled as preview/sample data. The interface
  is not connected to the observer API and does not render betting odds.
- **Git status:** No commit or push was requested or made. The interface and
  handoff changes are uncommitted. The user's existing MUI dependency changes
  and supplied `frontend/public/inspo/` images were preserved. The frontend is
  not deployed.
- **Infrastructure:** No production database, services, API, simulation
  runtime, or production match monitor was accessed or changed for this UI
  task.
- **Verification:** `npm run lint`, `npm run typecheck`, and `npm run build`
  passed. Browser checks exercised date/status filtering, standings
  conference switching, team search, match tabs, and the play-by-play action.
  At a 375-pixel viewport, no horizontal overflow was observed. Dependency
  inspection confirmed Next.js 16.5.1, TypeScript 6.0.3, MUI Material and
  icons 9.6.0, GSAP 3.15.1, and no installed Tailwind package.
- **Outcome:** The frontend is now a multi-screen, responsive visual prototype
  for reviewing the experience. Scores, team records, events, and player lines
  are examples rather than production facts; all live data integration remains
  future work.
- **Outstanding issues:** API-backed data loading, freshness/empty/error
  states, pagination for extensive history, and production deployment are not
  implemented. Existing logo/data rights status remains unchanged and
  unverified.
- **Next action:** Review the screens and interaction model; after the visual
  direction is approved, implement a typed API adapter using the existing
  observer endpoints and replace preview data without misrepresenting sample
  values as live.

### 2026-12-09 - Simplify interface header copy

- **Task:** Remove the league/season breadcrumb, preview header badge, generic
  league-center caption, and explanatory visible page headings/descriptions
  from the UI.
- **Implementation:** Removed those labels and the unused shared-shell styles;
  retained the sidebar's Sample data label so illustrative content remains
  clearly distinguished from live engine data, and removed its duplicate
  PREVIEW tag. Added
  `allowedDevOrigins: ["192.168.100.38"]` to `frontend/next.config.ts` for the
  reported LAN development browser origin. Page titles and the Game date
  control label remain available to assistive technology but are visually
  hidden.
- **Verification:** The local schedule page returns HTTP 200 and no longer
  renders the requested explanatory copy. `npm run lint` and
  `npm run typecheck` pass. No production services or data were accessed or
  changed.

### 2026-12-09 - Refine select focus indicator

- **Task:** Address the bright red outline visible around a focused date
  selector.
- **Finding and change:** The screenshot showed the global
  `select:focus-visible` outline, not a hover border. Selects no longer show a
  focus outline; other controls keep the existing accent outline.
- **Verification:** `npm run lint` and `npm run typecheck` pass, and the local
  Schedule route returns HTTP 200. No production services or data were
  accessed or changed.

### 2026-12-09 - Simplify the Schedule fixture list

- **Task:** Remove the date filter and date-group/count headings displayed
  before Schedule game cards, while retaining the fixture status pills.
- **Implementation:** The Schedule screen now presents its fixtures
  chronologically without date group headings or the date picker. Status
  filters (All fixtures, Upcoming, Live, Completed) remain; each card retains
  its own date.
- **Verification:** `npm run lint` and `npm run typecheck` pass. The local
  Schedule route returns HTTP 200 and renders the status pills without the
  date-picker or grouped game-count labels. No production services or data
  were accessed or changed.

### 2026-12-09 - Clear Schedule page content

- **Task:** Leave the shared sidebar/navigation intact and clear the Schedule
  route's main content area.
- **Implementation:** The Schedule page now renders no screen content; the
  app shell and sidebar are unchanged.
- **Verification:** `npm run lint` and `npm run typecheck` pass. The browser
  confirms the Schedule route displays the shared sidebar and an empty main
  landmark. No production services or data were accessed or changed.

### 2026-12-09 - Apply white theme and Schedule canvas

- **Task:** Make the project theme white and show a simple empty box on the
  Schedule page, with no glass or transparent effects.
- **Implementation:** Changed the shared design tokens and remaining
  dark-specific component colors to a light palette across the application,
  including the sidebar. The Schedule route now contains a solid white panel
  with a subtle border, 6px radius, centered width capped at 960px, and
  near-viewport height.
- **Verification:** `npm run lint` and `npm run typecheck` pass. Browser
  screenshots confirmed the white Schedule panel and matching light match
  details; `git diff --check` passes. No production services or data were
  accessed or changed.

### 2026-12-09 - Switch to dark-blue theme

- **Task:** Replace the recently applied white theme with a dark-blue theme
  across the app.
- **Implementation:** Changed the shared palette to navy page/surface colors,
  light text, and blue accents; updated hard-coded component colors to use the
  theme tokens. The Schedule surface remains solid and opaque, centered, and
  capped at 960px with a 6px radius and near-viewport height.
- **Verification:** `npm run lint` and `npm run typecheck` pass. Browser
  screenshots confirmed the dark-blue Schedule panel and Match Center. No
  production services or data were accessed or changed.

### 2026-12-09 - Reduce decorative outlines

- **Task:** Avoid repeated high-contrast outlines across the interface while
  retaining separators where they clarify data.
- **Implementation:** Removed outer borders from game cards, team cards,
  dashboards/panels, and shell decorations; retained subtle dividers in score
  tables, section headers, event rows, and functional controls. Theme line
  tokens are dark blue rather than white. The Schedule surface remains
  borderless.
- **Verification:** `npm run lint` and `npm run typecheck` pass. Browser
  screenshots checked Schedule and Match Center. No production services or
  data were accessed or changed.

### 2026-12-09 - Use the supplied sidebar logo

- **Task:** Replace the text-and-icon sidebar brand with
  `frontend/public/logo/logo.png`.
- **Implementation:** The sidebar brand link now displays the supplied logo
  image and retains its accessible Basketball Sim label and Games destination.
- **Verification:** `npm run lint` and `npm run typecheck` pass. The mobile
  sidebar was checked in the browser. No production services or data were
  accessed or changed.

### 2026-12-09 - Compact finished-game results

- **Task:** Match the supplied completed-game score-list reference.
- **Implementation:** Results now show each completed game as a compact row
  with Finished status, team marks and names, final score, and aligned quarter
  scores. The winning team appears first; date filtering and the existing
  Brooklyn-Miami detail link remain available.
- **Verification:** `npm run lint` and `npm run typecheck` pass. The Results
  screen was checked in the browser at mobile width. No production services or
  data were accessed or changed.

### 2026-12-09 - Add score rows to Schedule

- **Task:** Put the compact completed-game layout inside the Schedule panel.
- **Implementation:** Schedule now lists local fixtures for its selected date,
  showing status, team marks/names, scores, and periods in aligned rows. Its
  status pills and date selector filter the sample games; subdued metadata
  balances the stronger team and score hierarchy.
- **Verification:** `npm run lint` and `npm run typecheck` pass. The Schedule
  screen was checked in the browser at mobile width. No production services or
  data were accessed or changed.

### 2026-12-09 - Clear Match Center for redesign

- **Task:** Remove the current Match Center content and leave a centered panel
  for the planned redesign.
- **Implementation:** Removed the scoreboard, tabs, and detail panels from the
  Match Center route. It now renders one borderless dark-blue panel capped at
  the same 960px width and viewport height as Schedule; the shared sidebar is
  unchanged.
- **Verification:** `npm run lint` and `npm run typecheck` pass. The Match
  Center route was checked in the browser at mobile width. No production
  services or data were accessed or changed.

### 2026-12-09 - Add Match Center header

- **Task:** Build only the top section from the supplied match-detail reference,
  leaving the rest of the Match Center clear for later design.
- **Implementation:** Added the opposing team marks and names, date/time,
  score/status, primary match navigation, and secondary detail tabs. The layout
  adapts to narrow screens and intentionally omits the reference's favorite
  icons and all detail panels.
- **Verification:** Frontend lint and type-check pass. The live match route was
  checked at desktop and 375px mobile widths; the mobile page has no horizontal
  overflow. Tab buttons show active states only; their destination content is
  not implemented yet.

### 2026-12-09 - Refine Match Center navigation

- **Task:** Remove Odds and Video and show context-specific secondary pills.
- **Implementation:** Primary navigation now contains Match, H2H, and Standings.
  Match shows Summary, Player stats, Stats, Lineups, and Match history; H2H
  shows Overall, Home, and Away; Standings has no secondary pill row.

### 2026-12-09 - Add Match Center summary score table

- **Task:** Use the supplied compact score-table reference for Match > Summary.
- **Implementation:** Added away/home score rows with totals and available period
  scores, including overtime periods when present. Scheduled games show em dashes
  for scores that are not yet available.

### 2026-12-09 - Add Match Center stats layout

- **Task:** Add period filters and the team-stat comparison treatment shown in
  the supplied references.
- **Implementation:** Added Match and quarter selectors, rebound/other stat
  groups, and proportional comparison bars. Existing match totals populate
  rebounds, assists, turnovers, and fouls; unavailable metrics and
  quarter-specific values are shown as unavailable rather than fabricated.

### 2026-12-09 - Add H2H match rows

- **Task:** Render the H2H meeting list in the supplied compact layout, omitting
  country markers.
- **Implementation:** Added date, team marks/names, and aligned scores. Overall
  shows all meetings; Home and Away filter based on the current home team's
  venue role in each past meeting.

### 2026-12-09 - Refine live match clock display

- **Task:** Replace the raw countdown with a quarter and minute marker.
- **Implementation:** Live games now show the quarter plus the elapsed minute
  with a subtle pulse; the minute derives from the existing clock value. The
  pulse is disabled for reduced-motion preferences.

### 2026-12-09 - Show live quarter/minute in Schedule

- **Task:** Use the same live clock treatment in the Schedule game list.
- **Implementation:** Extracted shared period/minute formatting and applied it
  to live fixture rows; the raw countdown is no longer shown there.

### 2026-12-09 - Style live Match Center score

- **Task:** Match the supplied live scoreboard layout using the project's blue
  accent instead of the reference pink.
- **Implementation:** Live scores now use the blue accent and show the full
  quarter name beside the pulsing minute below the score.

### 2026-12-09 - Link live Schedule games

- **Task:** Make the live Schedule match open its Match Center page.
- **Implementation:** Schedule rows now link to Match Center when matching
  detail data exists, rather than linking only one hard-coded finished game.

### 2026-12-09 - Refine standings, date selection, and loading motion

- **Task:** Align the standings table, remove boxed rank numbers, improve the
  mobile Games date selector, use the supplied calendar icon, add route skeletons,
  and introduce distinctive GSAP motion.
- **Implementation:** Kept NBA conference filtering and existing preview
  standings fields, corrected table-cell alignment, and made playoff ranks plain
  blue text. Mobile standings keep GP, W, L, and differential visible without
  page overflow. The mobile Games dates now use a short active underline; the
  page uses `/icon/calender.png`. Added screen-shaped loading boundaries for all
  six routes and a GSAP court-line sweep that is disabled for reduced-motion
  users.
- **Loading limitation:** Preview screens currently render synchronously, so
  route skeletons appear only during Next.js route loading and are ready for
  future asynchronous data sources.

### 2026-12-09 - Refine Games cards and Results dates

- **Task:** Keep the Games date selector card on mobile while retaining the
  active underline, simplify the game cards, and organize Results by date.
- **Implementation:** Restored the Games date-selector surface without bringing
  back per-date boxes. Removed team abbreviations, quarter score strips, and
  the redundant details link from Games cards. Cards link as a whole only when
  matching Match Center data exists. Results now has a main boxed panel with
  selectable dates and date-grouped finals; the season remains the global
  competition selection.
- **Data limitation:** Preview games do not have round identifiers, so Results
  uses date filters and does not fabricate round categories.

### 2026-12-09 - Clear Results panel content

- **Task:** Remove the Results panel copy and content while keeping the box.
- **Implementation:** Removed the panel labels, game count, date controls, and
  preview game rows. The route now renders only its empty panel shell and
  accessible page title until the Results design is clarified.

### 2026-12-09 - Update main navigation icons and mobile indicator

- **Task:** Use the supplied basketball icon for Games and calendar icon for
  Schedule, with a short underline indicator on mobile.
- **Implementation:** Replaced the Games and Schedule navigation glyphs with
  `/icon/basketball.png` and `/icon/calender.png`. Mobile navigation now uses
  a centered underline for active, hovered, and keyboard-focused links instead
  of the selected-item background block. The Schedule date toolbar already
  uses the supplied calendar asset.

### 2026-12-09 - Apply supplied Results navigation icon

- **Task:** Use `/icon/results.png` for the Results item in the main navigation.
- **Implementation:** Replaced the Results navigation glyph with the supplied
  image, keeping its size and mobile underline behavior consistent with the
  Games and Schedule items.

### 2026-12-09 - Match Results list to Schedule

- **Task:** Use the Schedule box and team-row design for Results, show the game
  date instead of the Finished label, and allow opening match details.
- **Implementation:** Shared the fixture-list surface between Schedule and
  Results. Results lists completed games newest-first and substitutes each
  date for the status label. Rows link to Match Center only when matching
  detail data exists; other preview results remain non-clickable until details
  are available.

### 2026-12-09 - Add date filtering to Results

- **Task:** Reuse the Schedule date controller above the Results list, centered
  with a slightly wider control, and filter completed games by the selected day.
- **Implementation:** Extracted the Schedule date controller into a reusable
  component, preserving its arrows and date picker. Results starts on its latest
  completed game date and filters the shared fixture list as the date changes.
  The selector sits above the results panel with responsive spacing and sizing.

### 2026-12-09 - Remove frontend mock data

- **Task:** Clear mock content sitewide while preserving the UI and preparing
  for dynamic data with empty states.
- **Implementation:** Removed embedded sample teams, games, records, scores,
  period scores, players, events, and head-to-head meetings. Added a typed
  `basketball-data.ts` boundary with empty collections, changed date defaults
  from fixture dates to the current date, and added/updated empty states for
  games, schedule, results, standings, teams, and unavailable match routes.
  Removed the sample-data label and static competition option.
- **Validation:** Mobile browser checks confirmed all six routes render without
  sample records or horizontal overflow. Lint, TypeScript, production build,
  and `git diff --check` passed. No API integration or production changes were
  made.

### 2026-12-09 - Observer API and streaming architecture audit

- **Task:** Source-verify the observer API, evaluate access/security and
  streaming, map its data to the empty Next.js frontend, and document a
  staged implementation plan.
- **Scope:** Read-only inspection of server, schema, runtime persistence,
  frontend contracts, systemd template, and CloudFormation host template.
  No API requests, production mutations, simulation changes, or infrastructure
  changes were made. External references were reviewed from RFC 9110, OWASP,
  MDN, PostgreSQL, NGINX, and AWS documentation. The AWS documentation MCP
  did not initialize, so the official EC2 documentation was fetched directly.
- **Findings:** `server.py` implements GET-only read handlers. No route invokes
  simulation runtime operations or writes database state. The API is intended
  to bind to loopback; the reviewed CloudFormation security group has no
  ingress rules. No auth, CORS policy, or rate limiting exists in the source.
  PostgreSQL persists sequenced events atomically with match progress. Current
  SSE queries PostgreSQL once per second per connection, ignores
  `Last-Event-ID`, and has no explicit connection/backpressure controls.
- **Recommendation:** Keep public reads curated and same-origin through a
  secured HTTPS proxy; use SSE for one-way updates after fixing cursor recovery
  and replacing per-client polling with a notification-woken fan-out that
  queries durable event rows. Do not add a broker until measured scale
  requires it.
- **Deliverables:** Added the API reference, security review, streaming
  architecture, frontend data map, and implementation roadmap; updated this
  handoff and the runtime setup guide.
- **Verification:** Documentation whitespace and relative-link checks passed.
  No endpoint was called, no secret/config value was documented, and no
  runtime/frontend implementation was changed for this task.

### 2026-12-09 - Replace calendar gating with virtual competition rounds

- **Task:** Make virtual fixtures eligible from their competition-round state,
  independent of real-world NBA fixture dates, while preserving the existing
  simulation, teams, players, and runtime history.
- **Implementation:** Added deterministic assignment and validation for 82
  rounds of 15 games; persisted queued/active/intermission/completed round
  states; gated worker fixture claims on the active round; and configured the
  600-second default inter-round break through
  `BASKETBALL_SIM_INTERROUND_BREAK_SECONDS`. Existing production fixture
  records, tip-off values, historical data, and results were preserved.
  New match rows now persist `started_at`; prior matches with events were
  backfilled from their first committed event.
- **Git and deployment:** Commits `8eda1fa` and `afdc7cc` are pushed to `main`.
  Production EC2 `i-06cc16e0a6cdf58a6` runs source/package `afdc7cc`.
  Updating the checkout alone did not update the installed virtualenv package;
  the package was explicitly reinstalled before service startup. The
  production update procedure is now recorded in `docs/12-runtime-setup.md`.
- **Backup:** Before the runtime schema/data update, created
  `/var/backups/basketball-sim/runtime-before-virtual-rounds-20261209T1425Z.dump`
  (468,779,842 bytes; SHA-256
  `f82a90212e38940822d868117b7033a8c3aaca738755d5efdb1ceb2471a9829f`).
  `pg_restore --list` verified the archive. It remains on the instance; no
  off-host copy or full restore test was performed.
- **Production verification:** The 1,230 regular-season fixtures are assigned
  to 82 rounds; a query found zero rounds with other than 15 games or 30 unique
  teams. Round 1 activated at `14:28:34.250612Z`. All 15 fixtures had future
  `tipoff_utc` values when their matches started, and all 15 completed by
  `14:34:40.474227Z` without a manual start. The `completed_valid` check
  returned `15|15|15|15|15`: every match had a result/start/finish timestamp,
  result scores matched persisted scores, player box-score totals matched the
  team scores, and event counts/sequences reconciled. The current regular
  season has 18 finished and 1,212 scheduled fixtures (the earlier three
  finished fixtures were preserved); all 15 round-1 results are finished.
- **Current progression:** At `14:35:33Z`, the API, coordinator, and one worker
  were active and `/ready` reported `ready`. At `14:37:37Z`, round 1 remained
  in `intermission`; its
  `break_ends_at=2026-12-09T14:44:40.474227Z`, exactly 600 seconds after round
  completion, and round 2 remained queued. The season-scoped fixture API
  returned a non-null `round_number`.
- **Validation:** Full Python suite: 41 passed. Ruff and mypy passed. Frontend
  lint, TypeScript checking, and production build passed. Production round
  results, statistics, and events were read-only validated after execution.
- **Limitations and next action:** Round-2 production activation after the
  full break has not yet been observed. The deployed world has one worker;
  15 matches were persisted as running and time-sliced by that worker, not
  benchmarked as 15-way CPU-parallel execution. Postseason/next-season
  lifecycle, multiple worlds, 100-match capacity, and full backup restoration
  remain unimplemented or unverified. Verify round 2 activates automatically
  at or after `14:44:40.474227Z`; do not manually advance it.

### 2026-12-09 - Verify automatic second-round activation

- **Completion timestamp:** 2026-12-09T14:46:31Z.
- **Production verification:** The persisted break deadline was
  `2026-12-09T14:44:40.474227Z`. Round 2 became active at
  `2026-12-09T14:44:40.857809Z`, 0.383582 seconds after the deadline. At
  verification, all 15 round-2 fixtures had running matches. No manual start
  was issued. The API reported `ready`, one worker, a connected event listener,
  no listener error, and a 474 ms last-event delivery lag.
- **Outcome:** The first complete round-to-round transition is verified in
  production; fixture eligibility is driven by virtual round state rather
  than NBA tip-off timestamps.
- **Limitations:** This verifies round 1 to round 2 only. The season remains
  in progress; later-round behavior, postseason/next-season lifecycle,
  multi-world operation, and higher worker capacity are not established by
  this check.
