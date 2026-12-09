# API security and access-control review

## Scope and conclusion

This is a read-only source/configuration review of
`src/basketball_sim/runtime/server.py`, the API systemd template, and the
CloudFormation host template. No public endpoint, production API, or mutation
endpoint was called. The CloudFormation template is not proof of the live
account's current security-group state.

**No simulation-changing API route was found.** The server implements `GET`
handlers only; they select database records or read static files. No API route
starts, claims, pauses, resumes, advances, or terminates a match, and no route
creates/updates/deletes fixtures, results, standings, teams, players, or world
state. The separate coordinator and workers do mutate runtime state as part
of normal autonomous operation; those paths are not invoked by these GET
handlers.

That conclusion is implementation-specific, not a general claim that GET is
safe. RFC 9110 defines GET as a safe method by intended semantics, and
applications should not assign unsafe actions to safe methods. The handlers
here were inspected directly and found to perform reads. GET responses can
still disclose too much data or consume resources.

## Current exposure and controls

- The API defaults to `127.0.0.1:8080`, and the reviewed systemd template
  explicitly sets that bind address.
- The reviewed CloudFormation security group has no ingress rules and
  describes itself as no-inbound/SSM-only. Do not infer the live AWS state
  from a template alone.
- The API source contains no authentication, authorization, CORS allowlist,
  rate limiting, or explicit request/connection timeout controls.
- The API has no POST/PUT/PATCH/DELETE route; unimplemented HTTP methods are
  not mutation routes.
- SQL values are passed as bound parameters. Static asset requests resolve the
  file path and reject paths outside the allowed public directory.
- List query limits are bounded, but fixture/match lists lack cursor
  pagination. Repeated reads and open SSE streams can still consume DB
  connections, threads, CPU, and bandwidth.
- `/ready` returns `str(psycopg.Error)` to callers on a database exception.
  Keep it internal and replace the detail with a generic response before
  making it reachable from the public network.
- `/api/matches/{id}` exposes active lineups and player fatigue from the
  internal checkpoint snapshot. Team/player routes expose attributes,
  estimated profile/confidence/sample-size fields, imported history, and
  provenance. These are read-only but need an explicit public-data and rights
  decision.
- Event details are serialized from simulation event data. No independent
  allowlist or redaction layer exists.
- There is no public HTTPS/reverse-proxy path in the reviewed source/template
  configuration. The Next.js frontend has not been connected to this API.

## Route classification

The classification below is a **recommended product policy**, not a claim that
these routes are publicly reachable today. Every route is currently local/
internal by deployment intent; none has backend user authentication.

| Class | Routes | Recommendation |
|---|---|---|
| Public read-only candidates | `/health` (generic liveness), `/api/world` (sanitized), `/api/fixtures`, `/api/matches` (summary), `/api/standings`, `/api/teams` (curated fields), `/api/matches/{id}/events` and `/api/matches/{id}/players` (curated projections), `/assets/...` | Expose only behind HTTPS and a controlled reverse proxy after schema/data-rights review, bounded pagination, rate limits, and caching policy. Event/box-score access should be intentional and documented. |
| Public only after data review and shaping | `/api/players`, `/api/players/{id}`, `/api/teams/{id}`, `/api/matches/{id}` | Add response DTO allowlists. Decide whether player estimates, raw attributes, fatigue, active lineup, source fields, and source-derived data can be published. Do not expose snapshots wholesale. |
| Internal operational | `/ready` | Restrict to local health checks/monitoring. Never expose raw database errors or detailed process health to anonymous clients. |
| Restricted mutation | None in this API | Keep simulation controls in a separate authenticated operator plane if introduced. Do not add a mutation to a public GET route. |
| Internal/runtime-only | Coordinator, worker, scheduler and direct database operations | Not reachable through this HTTP API. Protect at OS/service/database layers; do not make them public as a side effect of frontend integration. |
| Administrative | None in this API | No admin route was found. Any future admin operation requires server-side authorization and audit logging. |

`GET /api/events?match_id=...` is an alias for reading ordered events for one
match; its query shape does not make it an all-world endpoint.

## Risk assessment

1. **Authentication/authorization:** absent. This is acceptable only while the
   API stays private/loopback. CORS does not authenticate callers and must not
   be treated as an access-control boundary.
2. **Excessive object/property exposure:** match snapshots and player/team
   endpoints expose internal or estimated fields without a public projection
   allowlist. Define public DTOs and review imported-data rights before any
   public deployment.
3. **Resource consumption:** bounded `limit` values help, but repeated requests
   are not rate-limited. Each SSE client owns a request thread and causes a new
   PostgreSQL query/connection about once per second. There is no stream cap,
   backpressure policy, or request timeout.
4. **Readiness disclosure:** raw database exception text is returned by
   `/ready`.
5. **Inventory and method clarity:** the live code is the route source of
   truth. Keep the route inventory synchronized and test that unsupported
   methods do not cause side effects.
6. **Cross-origin access:** no CORS headers/policy exist in this server.
   Cross-origin browser fetch will not be enabled until configured. Prefer
   same-origin reverse-proxy routing; if cross-origin is required, allow only
   the production frontend origins and necessary methods/headers.

These observations align with OWASP API Security 2023 concerns including
object/property authorization, unrestricted resource consumption, security
misconfiguration, and API inventory management. No exploit testing was
performed or needed to establish the source-level behavior.

## Recommended minimum public-read architecture

1. Keep PostgreSQL, coordinator, workers, and the Python API private. Put a
   maintained HTTPS reverse proxy in front; do not open database ports.
2. Initially expose only curated read routes. Remove `active_lineups`,
   `player_fatigue`, estimated-profile internals, and operational errors from
   public DTOs unless an explicit product decision says otherwise.
3. Use same-origin paths such as `/api/...` from the web app where practical.
   If CORS is necessary, allow exact origins, explicit methods/headers, and
   credentials only when required. Never use wildcard origin with credentials.
4. Add edge rate/connection limits for normal HTTP and SSE separately. Keep
   bounded response sizes and add cursor pagination for list/history routes.
5. Return generic client errors with correlation IDs; log details only on the
   server. Set appropriate cache headers only for stable public data.
6. Add contract tests asserting that read routes do not write/advance runtime
   state and that public DTOs exclude non-public fields. Keep any future
   operational controls on a separately authenticated and authorized surface.

References: [RFC 9110, safe methods](https://www.rfc-editor.org/rfc/rfc9110#section-9.2.1);
[MDN CORS](https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/CORS);
[OWASP API Security Top 10 2023](https://owasp.org/API-Security/editions/2023/en/0x11-t10/).
