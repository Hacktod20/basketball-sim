# Observer API reference

## Scope and verification

This reference inventories the implementation in
`src/basketball_sim/runtime/server.py` and its database reads. It is source
verified; no live API requests were made for this audit. Consequently, response
field names and shapes below are verified, but example data values are
intentionally not fabricated.

The service is a Python `ThreadingHTTPServer`, not FastAPI. It implements
`GET` only and defaults to `127.0.0.1:8080`. It reads the world selected by
`BASKETBALL_SIM_WORLD_ID` (default `fictional-nba-world-1`). JSON responses
use `Cache-Control: no-store`; static assets use a one-day public cache.

No route handler calls simulation advancement, fixture scheduling, or database
mutation. Route execution may read PostgreSQL or disk, and the SSE handler
holds a request thread open and polls PostgreSQL. This is a read-only observer,
not an administration API.

## Endpoint inventory

### Service and static content

| Method and path | Response | Access / effects |
|---|---|---|
| `GET /` | `frontend/public/index.html`, `text/html; charset=utf-8` | Disk read only. Serves the legacy observer page. |
| `GET /health` | `{"status":"alive"}` | No database read; process liveness only. |
| `GET /ready` | On success: `status`, `world_time`, `last_runtime_heartbeat`, `match_workers`; 503 responses use `{"status":"not_initialized"}` or `{"status":"degraded","error":...}`. | Reads world and runtime heartbeats. No mutation. Database exception text is returned verbatim on one error path; keep internal. |
| `GET /assets/{path}` | Raw file bytes with guessed MIME type; `404 {"error":"asset not found"}` when absent/outside the resolved root. | Disk read only under `frontend/public/`; traversal is constrained by resolving the path and checking that it remains beneath the allowed root. Asset publication rights are a separate question. |

### World and competitions

| Method and path | Response fields | Filters / effects |
|---|---|---|
| `GET /api/world` | Object: `id`, `status`, `world_time`, `updated_at`, `active_matches`, `scheduled_fixtures`, `finished_matches`. `404 {"error":"world not initialized"}` if absent. | One aggregate read of the selected world and fixtures. No mutation or query parameters. The counts come from fixture status. |
| `GET /api/standings` | Array of `{team_id, display_name, wins, losses, points_for, points_against}` ordered by wins, point differential, then team ID. | Reads standings joined to teams; no season filter, pagination, or mutation. Since the stored standings key includes season but the response/query omits it, multiple seasons could yield indistinguishable team rows. |

### Fixtures and matches

| Method and path | Response fields | Filters / effects |
|---|---|---|
| `GET /api/fixtures?status={status}&limit={n}` | Array of `{id, season_id, stage, home_team_id, away_team_id, status, tipoff_utc}` ordered by tipoff. | Optional status string; default limit 100, range 1–500. No offset/cursor/date/season filter. A status value is SQL-bound but not validated against known values. Read only. |
| `GET /api/matches?status={status}&limit={n}` | Array of `{id, fixture_id, status, event_sequence, period, home_points, away_points, started_at, finished_at}` ordered by most recently updated. | Optional status string; default limit 100, range 1–500. No offset/cursor/fixture filter. Read only. |
| `GET /api/matches/{match_id}` | Object: `id`, `fixture_id`, `status`, `event_sequence`, `home_points`, `away_points`, `period`, `game_clock_remaining_seconds`, `active_lineups`, `player_fatigue`, `result`, `started_at`, `finished_at`. Missing match: `404 {"error":"match not found"}`. | Reads a match record and fields from its stored snapshot. No mutation. It exposes lineups and fatigue that may be more detailed than a public match view needs. |
| `GET /api/matches/{match_id}/players` | Array of `{player_id, team_id, points, field_goals_made, field_goals_attempted, three_pointers_made, three_pointers_attempted, free_throws_made, free_throws_attempted, rebounds, assists, turnovers, minutes_seconds, personal_fouls}`. | Reads projected box scores ordered by team/player. No pagination or mutation. An unknown match produces an empty array rather than a not-found response. |

### Teams and players

| Method and path | Response fields | Filters / effects |
|---|---|---|
| `GET /api/teams` | Array of `{id, nba_team_id, abbreviation, display_name, conference, division, venue_timezone, logo_path}`. | Reads all teams for the selected world. No pagination/filter. |
| `GET /api/teams/{team_id}` | Object `{team, players}`. `team` has the same fields as a team-list item. `players` contains `{id, display_name, attributes, starter, roster_order}`. Missing team: `404 {"error":"team not found"}`. | Reads the team and its roster. Read only. `attributes` is stored player profile data, not a public-field allowlist. |
| `GET /api/players?limit={n}` | Array of `{id, display_name, first_season, last_season, position, height_inches, weight_pounds, derived_profile, confidence, sample_size}`. | Default limit 500, range 1–2,000. No pagination cursor. Reads imported NBA player/profile tables; unlike roster endpoints, it is not restricted to the selected world. |
| `GET /api/players/{player_id}` | Object: `id`, `display_name`, `position`, `height_inches`, `weight_pounds`, `attributes`, `profile_confidence`, `profile_sample_size`, `team_id`, `two_way`, `season_history`, `recent_games`. History entries are `{season, season_type, team_id, age, games_played, minutes, statistics, source}`; recent-game entries include `match_id`, points, shooting makes/attempts, rebounds, assists, turnovers, minutes, and personal fouls. | Up to 30 season rows and 50 simulated box-score rows, ordered newest first. Current roster membership is selected from the latest 2027 daily-roster row. Read only. Profile estimates, source provenance, and data rights need review before public presentation. |

### Match events and streaming

| Method and path | Response fields | Filters / effects |
|---|---|---|
| `GET /api/events?match_id={id}&after={sequence}&limit={n}` | Array of event records: `sequence`, `event_id`, `event_type`, `period`, `game_clock_remaining_seconds`, `team_id`, `player_id`, `points`, `details`. Missing `match_id`: `400 {"error":"match_id is required"}`. | `after` is exclusive, default 0, range 0–2^63−1. `limit` defaults to 200, range 1–1,000. This is a match-event query despite its global-looking path. Unknown match IDs return an empty array. |
| `GET /api/matches/{match_id}/events?after={sequence}&limit={n}` | Same event-record array as above. | Incremental ordered replay for one match; no mutation. Unknown match IDs return an empty array. |
| `GET /api/matches/{match_id}/events?stream=1&after={sequence}` | `text/event-stream`; each message has `id: {sequence}` and JSON `data` with the same event fields. An idle stream sends `: keepalive`. | Reads at most 200 events per query, opens a new DB connection/query per connection per second, then sleeps one second. There is no client connection cap, cursor-header handling, or explicit existence check. A stream for an unknown match remains open with keepalives. |

All numeric query parameters use integer parsing and range validation; invalid
values return `400 {"error":"{parameter} must be an integer"}` or
`400 {"error":"{parameter} must be between {min} and {max}"}`. The first
occurrence of a repeated query parameter is used.

Unknown routes return `404 {"error":"not found"}`. Only `do_GET` is defined;
other HTTP methods are not supported and are handled by the standard library's
method-not-implemented response. There is no request body contract. Most
database-backed routes do not have a route-wide, normalized JSON error
response; `/ready` is the exception and currently includes raw DB exception
text.

## Event and persistence contract

`match_events` stores `world_id`, `match_id`, a per-match `sequence`,
`event_id`, type, period, remaining game-clock seconds, optional team/player,
points, JSON details, and commit timestamp. The schema enforces
`PRIMARY KEY (match_id, sequence)` and globally unique `event_id`.
`MatchSession.emit` increments the sequence and derives the event ID from the
match ID, sequence, and event type.

The worker's `advance_match` transaction atomically writes generated events,
the match snapshot/state, player box-score projection, and final result/
standings effects. The writer tolerates a repeated sequence only when the
stored event ID matches. PostgreSQL rows are durable history; an SSE
connection is only a delivery mechanism.

The API event payload does not contain a complete updated match snapshot,
current authoritative score projection, or complete player statistics on
every message. Clients need an initial match/box-score read and a defined
refresh/delta contract for those projections.

## Frontend suitability

The unversioned endpoints documented above are legacy and are not the current
browser-facing contract. The Next.js frontend uses the versioned `/api/v1`
routes described below. See
[Frontend Data Integration Map](./frontend-data-integration-map.md) and
[API Security & Access-Control Review](./api-security-review.md).

## Versioned virtual-round observer fields

The current frontend uses the versioned `/api/v1` observer API. `GET
/api/v1/world` includes `current_season_id`, `current_round` (round number,
status, activation/completion timestamps, and optional break deadline),
`round_count`, and `last_completed_round_number`. `GET /api/v1/fixtures`
accepts `season_id` and `round_number` filters and returns each fixture's
`round_number`.

The stored fixture `tipoff_at` remains available as source schedule metadata;
it does not determine when a virtual-round match starts. Round-based observer
pages should group and select fixtures by `round_number`, not by
`tipoff_at`. World activity stream messages include top-level `match_id`,
`event_id`, and `match_sequence` fields for activity links and reconciliation.
