# API and frontend integration roadmap

This roadmap is based on the source audit in
[API Reference](./api-reference.md), the access review in
[API Security & Access-Control Review](./api-security-review.md), and the
streaming proposal in [Real-Time Streaming Architecture](./realtime-streaming-architecture.md).
It is a proposal, not authorization to change production.

## Phase 0: Contract and exposure decisions

**Existing:** Read-only HTTP handlers; bounded numeric limits; parameterized
SQL; typed but empty frontend display contracts.

**Decide first:** Public data allowlist and source-data rights; same-origin
proxy versus exact-origin CORS; world-level versus match subscriptions; public
event descriptions; cache/freshness expectations. Record a versioned API
contract that distinguishes public DTOs from internal match snapshots.

**Acceptance:** Each UI experience maps to a real response shape; all exposed
fields are approved; no example/mock data is confused with production.

## Phase 1: Safe read API foundation

**Modify API later:** Add stable public DTOs, response validation, cursor
pagination for fixtures/matches/players/history, date/season filters, and
display-ready team/match relationships. Make `/ready` internal and remove raw
database exception text. Set exact origin/security headers only if a separate
origin is required. Add edge rate limits and connection limits at the
reverse-proxy layer.

**Test:** Contract tests for success/not-found/invalid query responses; verify
read endpoints never mutate database/world state; test all public routes
against the field allowlist. No production mutation testing.

## Phase 2: Efficient durable SSE delivery

**Existing:** Durable ordered match events, stable event IDs, event sequence
cursor, JSON replay endpoint, and an SSE prototype.

**Modify API/runtime boundary later:** Honor `Last-Event-ID`; validate match
existence; implement replay-on-reconnect with duplicate/gap behavior; add a
single PostgreSQL notification listener as a wake-up source and use the event
table for catch-up; add bounded per-client queues, disconnect handling,
stream/connection limits, and metrics. Add a compact versioned match delta or
explicit projection refresh contract. Define a world activity feed separately.

**Test:** Subscribe/commit race, reconnect after dropped connection, duplicate
notifications, listener restart, worker/API restart, slow consumer,
unknown-match request, multi-tab behavior, and query rate versus active
connections. Do not test by starting or changing production matches.

## Phase 3: Frontend read integration

Map API DTOs through a typed validation/adapter layer into existing UI
contracts. Fetch stable pages over HTTP, cache stable data separately, and
display API-backed empty/loading/error states. Do not add a frontend timer as a
simulation source or call administrative/runtime controls.

## Phase 4: Live UI integration

Bootstrap match state + current sequence; open a shared SSE subscription;
apply ordered events and documented deltas idempotently; recover through
durable replay. Start with one match-center subscription and a compact world
feed. Validate reconnects and accessibility of live status updates before
public launch.

## Phase 5: Measure before scaling

Measure API/DB connection count, event lag, query rates, open stream count,
memory per connection, slow-client behavior, CPU and EC2 CPU-credit balance
under representative load. The documented host is a `t3a.medium` with 2 vCPU
and 4 GiB RAM; no viewer-capacity benchmark exists. Keep the architecture on
one API/event hub until measurements justify a separate broker or more
instances.

## Recommended first implementation

First agree and implement **Phase 0 plus the public read DTO/security
foundation in Phase 1**, then make SSE cursor recovery and efficient delivery
Phase 2. Integrating the frontend before the API contract, privacy allowlist,
and reconnect semantics are stable would couple the UI to internal snapshot
fields and duplicate-prone streaming behavior.
