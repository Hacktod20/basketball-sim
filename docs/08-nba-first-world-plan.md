# Basketball Sim — NBA-First Data and World-Time Plan

**Status:** Historical direction and source plan. The NBA import has since been implemented and verified on EC2; current counts and unresolved rights are recorded in [Project Memory and Handoff](./PROJECT_MEMORY_AND_HANDOFF.md).
**Related research:** [01 — Basketball knowledge, rules and simulation research](./01.md)
**Related architecture:** [02 — World architecture](./02-world-architecture.md)

## 1. Product direction

The target is an autonomous basketball world, not a graphics demo or a score
generator:

- The server owns the world clock, fixture calendar, match state, decisions,
  outcomes, statistics, and competition progression.
- Basketball outcomes emerge from the current state, player/team capabilities,
  tactics, opponent context, rules, and a match-specific random stream.
- Fixtures are generated from a versioned **NBA-format schedule profile**.
  Basketball Sim is not importing or replaying the official NBA fixture list.
- Fixtures start automatically at their persisted tip-off time, using
  real-world time. The game clock and the wall clock remain separate.
- A browser or future renderer is an observer. The world continues if no client
  is connected.
- Simulated results must be identified as generated results, not actual NBA
  scores or live game data.

The current research baseline describes 30 NBA teams and 82 regular-season
games per team for 2026–27. That is a starting format constraint, not a
complete schedule-generation specification. Exact opponent counts, home/away
balance, calendar windows, rest/travel constraints, current standings
tiebreakers, Cup integration, and postseason rules must be verified and
versioned before they become production rules. See [01.md](./01.md).

## 2. What "real-world time" means

Store these separately:

1. **World time:** UTC, used for fixture starts, persistence, leases, and
   ordering across venues.
2. **Venue-local time:** IANA timezone, used to generate and display the local
   tip-off calendar, including daylight-saving changes.
3. **Game time:** NBA period and shot clocks, which advance or stop under the
   rules.
4. **Match elapsed time:** wall-clock time since tip-off, including dead balls,
   timeouts, reviews, and intermissions.

A game is not completed by advancing 48 game-clock minutes in 48 wall-clock
minutes. The engine needs a calibrated model for the elapsed time consumed by
actions and stoppages. Until that is calibrated, outputs must not claim
broadcast-accurate pacing.

Each persisted event should retain its match sequence, game-clock state, and
world timestamp. The simulation process does not sleep inside the basketball
transition function; the world coordinator schedules due work. If the service
falls behind, it exposes lag. Outage recovery must be explicit; it must not
silently jump a match to a completed score or pretend late-generated events
happened on time.

## 3. NBA-format schedule generator

Treat fixture generation as its own versioned competition subsystem, not
random date assignment.

### Inputs

- Season start/end and allowed game dates.
- 30 stable franchise IDs, conference/division membership, home venue, and
  venue timezone.
- Versioned opponent-count and home/away constraints.
- Allowed tip-off windows by venue-local weekday/date.
- Rest, back-to-back, travel, and arena availability constraints that the
  selected schedule profile actually supports.
- A deterministic schedule-generation seed and algorithm version.
- Competition overlays enabled for that season, such as NBA Cup fixtures.

### Required output and validation

- Persist every fixture, both teams, home/away assignment, competition/stage,
  UTC tip-off, venue-local timezone, and schedule-profile version.
- Reject schedules where a team is assigned overlapping games, a team exceeds
  the configured game count, or any required opponent/home-away constraint is
  violated.
- Generate the same schedule for the same immutable inputs and schedule seed.
- Store the generated schedule before the season starts; do not generate or
  change fixtures opportunistically while games are running.
- Amend a live season only through an audited, versioned schedule revision.

The first implementation should distinguish **verified league constraints**
from optional realism constraints. Build a validator first. Do not label a
generated calendar "NBA-equivalent" until its opponent matrix, home/away
balance, and season rules have been checked against authoritative current
sources. Travel/rest optimization can be improved later without changing the
fixture/event contract.

The 100-game performance target is separate from the real league schedule. A
single 30-team league cannot have 100 simultaneous fixtures without teams
playing more than one game at once. Prove 100-game capacity with independent
test worlds; keep the production NBA schedule realistic.

## 4. Standings and competition tables

Standings are derived from completed simulated results. They are never a
separate random ranking or manually edited source of truth.

Keep the following projections separate:

- **Regular-season conference standings:** generated regular-season results
  produce wins/losses and any other verified NBA table fields.
- **Division standings/records:** expose only if required by the selected
  rules and product; do not let an old tiebreak order leak into a new season.
- **NBA Cup group tables:** use the season-specific group rules and tiebreaker
  sequence. A match can affect Cup standings and regular-season standings
  differently.
- **Play-In and playoff qualification/brackets:** consume the final
  regular-season standings and their versioned qualification rules.
- **Player/team season statistics:** include a game only when that competition
  edition says it is eligible.

Store a standings ruleset version and source-result watermark with each
projection. A projection must be rebuildable from completed results. Tie
resolution should be a deterministic rules procedure; never fall back to an
unexplained alphabetical ordering or random choice unless the current rules
explicitly require a drawing.

### Recommended release sequence

1. Generate a valid regular-season calendar and compute conference tables.
2. Add the season-specific NBA Cup overlay and its separate group table.
3. Add Play-In, playoff seeding, and best-of-seven series.

This order establishes the league table before qualification and brackets
depend on it. It does not prevent the architecture from representing Cup games
from the start.

## 5. Data needed to make players and teams behave plausibly

Do not collect "all NBA data" without a model field that uses it. Start with a
field-to-model inventory:

| Data group | Initial fields/records | Model or world use |
|---|---|---|
| Franchises | Stable ID, display identity, conference/division, venue, timezone | Schedule and home/away context |
| Rosters | Stable player ID, team membership and effective dates, position/role, active status | Eligible players, lineups, substitutions |
| Player profile | Shooting by region/type, finishing, passing, handling, rebounding, defense, fouling, speed/stamina, tendencies | Action choice and conditional outcomes |
| Team profile | Pace, transition, shot mix, ball movement, pressure, scheme and rebounding tendencies | Team-level action choice |
| Historical team/player stats | Game logs, box scores, minutes, attempts/makes, rebounds, assists, turnovers, fouls; advanced or shot-location data where permitted | Calibration and held-out validation |
| Historical play-by-play/timing | Event sequence and timestamps where lawfully available | Action ordering and real-world pacing calibration |
| Rules/format | Exact rulebook edition, regular-season table/tiebreak rules, schedule profile, Cup and postseason configuration | Legal transitions and competition lifecycle |
| Availability | Injury/rest/active status only if sourced and permitted; otherwise a declared simulator policy | Roster availability and load management |

Some desired skills (for example, screen quality, defensive positioning, or
decision quality) may not be directly represented in box scores. If inferred,
they are **model estimates**, not observed facts. Store their derivation,
confidence, source dataset, and model version.

Use the smallest historical sample that supports each calibration objective:
for example, a chosen season or several seasons for player/team distributions,
plus a separate holdout period. Historical results calibrate behavior; they do
not become the simulated season's results.

## 6. Versioned data pipeline

Use an offline ingestion path:

```text
approved source + licence/provenance record
  -> immutable raw snapshot
  -> normalized team/player/game records
  -> schema and quality validation
  -> versioned model-input snapshot
  -> PostgreSQL seed/configuration tables
  -> frozen match inputs at fixture activation
```

For each imported field, retain its source, retrieval date, applicable season,
licence/terms decision, transformation, and version. Keep raw research files
separate from the production rows used by a match. Existing matches keep their
frozen roster, ratings, rules, schedule version, and random seed if source data
is updated later.

No live NBA data feed is required for the proposed autonomous world. The
runtime uses locally stored, versioned inputs and generated outcomes. Data
updates are explicit administrative imports, not hidden network lookups during
a possession.

## 7. Identity and licensing

Using a prefix, abbreviation, or a label such as `S. [team name]` does not by
itself establish permission to use a recognizable team identity, mark, player
identity, or sourced statistics. Keep internal IDs independent from display
labels and assets. Before public/commercial release, review the applicable
rights and terms with qualified counsel or obtain the necessary licences.

If that review is not complete, the engine can be built with fictional player
profiles and neutral display identities. The data schema should support real
franchise/player mappings later without making them necessary for simulation.

### Verified source audit (2026-12-08)

The public catalog at `basketball-data.billmill.org/nba/nba.duckdb` was attached
read-only to inspect its table schemas and `metadata` table; no player, game,
or logo files were imported.

| Source | Provenance and rights evidence | Result |
|---|---|---|
| `llimllib/nba_data` | Its README identifies `stats.nba.com` and ESPN as upstream sources. GitHub reports no repository license, and the repository has no root license file establishing rights to redistribute the underlying NBA/ESPN data. | Schema and coverage metadata inspected only; no records copied into Basketball Sim or PostgreSQL. |
| `frertommy/team-logos` | GitHub reports no repository license or root license file. Its README says logos are current official crests sourced from ESPN and identifies them as trademarks of their owners. | No logos copied. |
| `sportsdataverse/sdv-assets` | GitHub reports no repository license or root license file. Its README says marks belong to their owners and are archived for SportsDataverse's analytical use. | No logos copied. |

The catalog's metadata, updated on 2026-12-08, reports the NBA stats views
`player_seasons`, `player_season_stats`, `player_game_logs`, `game_events`,
`game_rotations`, and `player_game_status` for season years 1997-2027 (31
seasons); `injury_report` for 2019-2027; and `rosters_daily` for 2027 only.
ESPN `player_box` and `player_details` are listed for 2019-2027. `players` is
a derived identity table, rather than a season-partitioned dataset. Season
years use the ending-year convention, so 2027 means 2026-27.

The inspected schemas also expose material profile gaps: `players` contains an
NBA ID, name, and first/last season, but no birth date; season stats contain
age, height, weight, country, college, and draft fields; daily rosters contain
jersey number, position, two-way status, and acquisition text, but are only
available for 2027. Season stats use a traded player's last team for that
season, so they are not a substitute for team-membership history. Box-score
and play-by-play fields can inform performance tendencies, but do not directly
measure speed, strength, vertical ability, or many tactical skills.

Public availability and repository attribution do not establish permission to
copy these databases or official marks. Therefore no real NBA rows or team
logos have been integrated, and the current simulation still uses its
generated player profiles. Ingestion should proceed only from a source or
snapshot whose applicable reuse permission is established; derived ratings
must remain clearly labeled as estimates with provenance, confidence, and a
version.

## 8. First implementation sequence

1. Create domain schemas for franchises, roster snapshots, player/team model
   inputs, schedule profiles, generated fixtures, and versioned results.
2. Create a small fictional seed dataset and schedule validator. This permits
   engine work before real-data permissions are resolved.
3. Implement a deterministic schedule generator and standings reducer, with
   tests for configured constraints and repeatability.
4. Implement one game's action-based state transitions and real-time pacing
   contract using the same frozen inputs and event schema.
5. Add PostgreSQL persistence, restart/replay, and autonomous due-fixture
   execution.
6. Calibrate player/team parameters and event timing from permitted historical
   data; compare distributions on held-out games.
7. Benchmark 100 simultaneous game workloads across independent test worlds,
   with full persistence and delivery enabled, before sizing production.

The first always-on AWS starter host is provisioned in `us-east-1` as stack
`basketball-sim-starter-live-v2`: `t3a.medium`, 50-GiB encrypted gp3, Amazon
Linux 2023, and Session Manager access with no inbound security-group rules.
The instance reached `running` and registered `Online` in Systems Manager.
Bootstrap completed successfully; Python 3.12.16, Git 2.50.1, and Docker
25.0.14 are installed, and Docker and the SSM agent are active. This is a
development host, not a validated 100-game capacity baseline; see
[`05-runtime-and-operations.md`](./05-runtime-and-operations.md) for sizing
and budget caveats.

The host was provisioned using the currently authenticated root identity
because that is the AWS access the owner approved. Root credentials were not
placed on the instance. Use a least-privilege IAM role for future operations.
No CloudTrail trail was configured in `us-east-1` at provisioning time, so
durable trail-based auditing and Session Manager session logging still need to
be enabled before production.
