# Frontend data integration map

## Current frontend boundary

The Next.js App Router frontend has Games, Schedule, Results, Standings, Teams,
and Match Center designs. `frontend/src/lib/basketball-data.ts` defines
display-oriented TypeScript contracts, but `teams`, `games`, and
`matchDetails` are empty. No API adapter, fetch layer, stream subscription,
authentication, or live timer is implemented. The current Match Center route
uses the local `getGame`/`matchDetails` collections and displays not-found
until real data is wired in.

These TypeScript interfaces are not the same as the API's snake_case records.
Integration needs a mapping/validation boundary; do not populate the frontend
with invented defaults for fields the API does not provide.

## Experience-to-API mapping

| Experience | Existing API sources and available data | Freshness / transport | Gaps and notes |
|---|---|---|---|
| Live world overview | `GET /api/world` has world status/time and active, scheduled, finished counts; `GET /api/matches?status=running` has active match summaries. | HTTP initial snapshot; future world SSE for live counts and score/status changes. | No world-level event stream; no match/team display names in the match list. `/api/world` counts fixtures, not a separately projected current match index. |
| Live match center | `GET /api/matches/{id}` for status, score, period, clock and event cursor; `/players` for box scores; `/events?after=N` or SSE for play-by-play. | Snapshot + SSE. Re-read only after reconnect/reset or for defined projection refreshes. | Current match payload exposes lineups/fatigue. Event messages omit a complete score/stat delta. Clock does not stream on an independent tick. EventSource resume header is ignored today. |
| Schedules | `GET /api/fixtures` supplies stage, team IDs, status, tipoff and season ID. `GET /api/teams` supplies team display details. | HTTP; cache briefly or revalidate when world/fixture changes. | No date, season, or competition query; only status and limit. Need cursor/date filtering and display-name join in API or client lookup. |
| Results/history | `GET /api/matches?status=finished`, match detail, match players and event replay. | HTTP; historical rows are stable and cacheable after finalization. | No final-results endpoint keyed by date/season/stage and no pagination cursor. `matches` does not supply team names or the fixture's tipoff/stage. A past/future status field list is source-defined, not formally versioned. |
| Standings | `GET /api/standings`: team ID/name, wins/losses, points for/against. | HTTP; refresh after completed match or low-frequency revalidation. | No season/competition selector, games-back, streak, seed, conference rank, or tiebreaker explanation. Current API's sort is wins, point differential, team ID only. |
| Team profiles | `GET /api/teams/{id}`: team fields and roster entries with stored attributes/starter/order; match schedule/results can be joined from fixtures/matches. | HTTP; stable roster data cached, status/result data refreshed. | No team aggregate season/player stats, recent form, venue name, or explicit fixture relationships. Check public-data rights and filter internal attributes. |
| Player profiles/statistics | `GET /api/players/{id}`: identity, physical fields, estimated attributes/confidence/sample size, historical seasons, recent simulated box scores. Match `/players` supplies current game lines. | HTTP; profile/history cacheable, current match line live via match stream or projection refresh. | Need rights review and public field allowlist. No season aggregate stats for this simulated world, injuries/availability, career totals, or stable pagination. Player `team_id` is from the latest 2027 source roster query, not necessarily a date-aware simulation-world roster. |
| Match timeline/play-by-play | Event replay and SSE fields: sequence, event ID/type, period, remaining seconds, team/player IDs, points and details. | HTTP replay to seed; SSE for new events. | There is no descriptions/localization layer or timeline DTO; UI must not invent descriptions. Validate event detail fields and provide a stable public description contract. |
| Team/player comparisons and H2H | No dedicated endpoint. Some simulated player recent-game rows exist; there is no H2H record API. | Normal HTTP if added. | Requires explicit query contracts, aggregation, pagination, source provenance, and competition scope. |
| World activity/recent events | `/api/events` only returns one match's events when `match_id` is supplied. | HTTP snapshot for now; future world SSE / paginated activity feed. | No all-world feed, event categorization/summary, or retention policy. Do not fan out browser subscriptions to every match. |

## API fields versus frontend types

- `Team` in the UI requires `wins`, `losses`, `pointsFor`, and `pointsAgainst`;
  the team endpoint does not include them. Join standings by `team_id`.
- UI `Game` expects display date/tipoff, home/away names or IDs, venue, score,
  period and clock. Fixtures contain `tipoff_utc` and team IDs; match summaries
  contain scores/status/period but no fixture date or team names. A typed
  adapter must join those sources or the API should provide one display-ready
  fixture/match resource.
- UI `PlayerLine` can be mapped to match-box-score numeric fields, but strings
  such as formatted minutes and shooting percentages require presentation
  formatting, not storage-side fabricated values.
- UI `GameEvent` expects a `clock` string and `description`; API records have
  integer remaining seconds and `details`. Create a documented, versioned event
  presentation contract before mapping; do not assume every event's `details`
  contains a human description.
- UI `MatchDetail` expects team aggregates and head-to-head `meetings`, neither
  currently available as a dedicated API response.
- Event sequence and match `event_sequence` are useful cursors; use them to
  avoid duplicate play-by-play and detect gaps.

## Recommended integration sequence

1. **Define public versioned DTOs.** Decide whether the frontend is served
   same-origin. Add allowlisted endpoint schemas and mark nullable/optional
   values explicitly. Keep database naming out of the frontend contract.
2. **Initial page data.** Use server-side fetches or one shared client cache
   for world, schedules, results, teams, and standings. Prefer a purpose-built
   fixture/match summary response to multiple list joins when the route needs
   one coherent card dataset.
3. **Live match bootstrap.** Fetch match summary and box-score snapshot with
   its `event_sequence`; seed timeline with a bounded recent event page. Then
   open one SSE subscription using that cursor.
4. **Incremental state.** Apply ordered event messages idempotently by sequence
   and `event_id`. Apply score/status/stat deltas only when explicitly part of
   the API contract; otherwise re-fetch the compact relevant projection at
   defined checkpoints, not the whole match record on every event.
5. **Recovery.** Use SSE `Last-Event-ID` support and ordered durable replay.
   On reconnect, deduplicate by cursor; if the received sequence skips, replay
   from the last applied sequence before presenting the stream as current.
6. **Share live data.** Keep one subscription per match per browser application
   and expose it through a shared store/cache to header, score, timeline, and
   statistics components. Close it when there are no subscribers. A world
   overview should have one world feed, not one stream per match.
7. **Separate stable data.** Cache team identity, static assets, historical
   results, and profile history independently from rapidly changing match
   state. Do not use frontend timers to generate game events or authoritative
   game clocks.
8. **State UX.** Preserve explicit loading, empty, stale/reconnecting, and
   error states. The empty collections are intentional; do not restore sample
   content as if it were live.

No additional frontend package is required to begin this work; first settle
the transport and API contract. Any later dependency choice should follow an
approved implementation task.
