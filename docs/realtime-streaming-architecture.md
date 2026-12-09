# Real-time streaming architecture

## Recommendation

Use **Server-Sent Events (SSE) for the initial browser-to-world live-update
channel**, with ordinary HTTP reads for snapshots, schedules, profiles,
standings, and history. The browser only needs to observe simulation changes;
it does not send game commands. WebSockets add bidirectional protocol and
connection-management complexity without a present requirement.

Do not treat the current SSE implementation as production-ready. It is a useful
prototype that can replay durable events, but it polls PostgreSQL once per
second per open connection, ignores `Last-Event-ID`, and does not define
backpressure, connection caps, or public auth. Improve the delivery layer
before connecting the frontend.

## What exists today

### Authoritative state

The world coordinator, workers, and PostgreSQL-backed runtime own simulation
progress. The match snapshot contains score, clock, period, possession, player
state/fatigue, RNG state, and (for the spatial engine) court/ball state. A
worker restores that checkpoint and advances the match independently of
browsers.

### Durable event log

Generated events are stored in `match_events` with a monotonically increasing
per-match sequence and a unique stable `event_id`. The worker commits events,
checkpoint, player box-score projection, and relevant final result/standings
changes atomically. This log is the recoverable history; a network connection
is not the authority.

### Current distribution

`GET /api/matches/{id}/events?stream=1&after=N` sends SSE messages with
`id: sequence` and event JSON. It queries only event rows newer than `after`,
up to 200 per query. When there are no rows, it sends a comment keepalive.
However, every connected stream thread opens a database connection and checks
again after one second. It catches client disconnect errors but has no explicit
DB error frame, stream cap, or slow-client policy. It does not check whether a
match exists before opening the stream.

The API does not process the standard `Last-Event-ID` header. The browser
reconnects automatically, but the server resumes from the original URL's
`after` value, potentially replaying duplicates from that cursor and replaying
large amounts of history. Client deduplication can mitigate duplicates, but is
not a substitute for correct server resume semantics.

The event frame is not a full match update. It includes sequence, event ID,
type, period, remaining game clock, team/player IDs, points, and details. It
does not carry a complete authoritative score/box-score snapshot on every
event. The API has a separate match snapshot and player box-score endpoint.

## Transport comparison for this system

| Approach | Fit | Resource and operational considerations |
|---|---|---|
| SSE | Best first transport for one-way live scores/events. Simple HTTP response, text event framing, native browser `EventSource` reconnect, event IDs, and comments for keepalive. Separate event types can represent match/world updates. | One long-lived HTTP connection per subscription. The existing per-connection polling is the costly part, not SSE itself. Browser connection limits can matter under HTTP/1.x and multiple tabs; HTTP/2 multiplexing helps. Reverse proxies must stream rather than buffer and must have suitable idle/read timeouts. |
| WebSockets | Appropriate if the product later needs low-latency client commands, interactive collaboration, frequent client-to-server messages, or a unified multiplexed session. | Requires protocol upgrade, heartbeats, reconnect/cursor protocol, auth and lifecycle handling. Browser WebSocket API has no built-in backpressure, so a slow client can buffer messages and consume memory/CPU. No present bidirectional requirement justifies this cost. |
| Short polling | Simple fallback for small, infrequent world summaries or static lists. | Repeated requests create work even when nothing changes. Poll only compact summary resources at a deliberate low cadence; do not poll full match details or event history to fake a stream. |
| Long polling | Can be a compatibility fallback where a long-lived stream is unsupported. | Repeated HTTP request cycles and server waiters; adds complexity without improving on SSE for current one-way browser updates. |
| PostgreSQL `LISTEN`/`NOTIFY` | Not a browser transport. Useful internally as a wake-up signal from worker transactions to a single API event hub. | Notifications are delivered after commit, have a limited payload, can be coalesced for duplicate channel/payload notifications within a transaction, and are not durable replay. Always use them as a hint to query `match_events`; the table remains the source of truth. |

MDN documents SSE as one-way, reconnecting by default, supporting event IDs
and keepalive comments. It also notes the low per-origin SSE connection limit
in browsers without HTTP/2. MDN's WebSocket API reference notes the browser API
does not provide backpressure. NGINX documents that proxy response buffering
must be disabled to pass upstream data synchronously. PostgreSQL documents
`LISTEN`/`NOTIFY` transaction behavior, ordering, and the listener's initial
query race.

## Proposed event delivery flow

1. **Initial load:** fetch a sanitized match snapshot and its player box-score
   projection over HTTP. The match response includes `event_sequence = N`.
2. **Subscribe:** open an SSE stream using that sequence as the exclusive
   cursor. A commit between snapshot read and subscription is included by the
   first catch-up query for `sequence > N`.
3. **Wake on durable writes:** have the API process maintain one dedicated
   PostgreSQL listener for a small notification channel. The worker emits a
   compact `pg_notify` wake-up in the same transaction that persists events.
   PostgreSQL delivers it after commit. Payload should be an identifier/hint,
   not the authoritative event contents.
4. **Read and fan out:** on notification, query committed rows by
   `(match_id, sequence > last_published)` in order, then distribute those
   rows to interested SSE subscribers. Periodically reconcile from each
   subscriber's last sequence or on reconnect so a missed notification cannot
   lose data.
5. **Reconnect:** accept `Last-Event-ID` as well as an explicit `after`
   cursor; validate it; replay durable events in sequence. Treat event IDs and
   sequence numbers as the deduplication contract. If a cursor is invalid or
   too old for future retention policies, return an explicit reset/snapshot
   instruction rather than silently skipping.
6. **Slow clients:** use bounded per-subscriber queues. If a client cannot
   keep up, close it with a recoverable reason; it reconnects and replays from
   its last acknowledged sequence. Never let a slow subscriber block a
   simulation worker or the shared event publisher.
7. **Projections:** send event records for play-by-play plus a compact
   versioned match delta (score/status/period/clock and relevant box-score
   changes), or notify the frontend to refetch a small projection at defined
   milestones. Avoid sending the whole snapshot for every play.

The subscription flow must be tested for duplicate delivery, gaps, concurrent
commit/subscription races, process restart, and unknown match IDs before the
frontend depends on it.

## World and multi-match subscriptions

Current SSE supports one match ID per stream. A match-center page can use one
stream. The world overview should not open one connection per live match:
provide a future world activity stream that carries compact match status/score
changes and optionally lets one client subscribe to selected match IDs over
one connection. For the present single API process, an in-process registry fed
by one PostgreSQL listener is enough; do not add Redis/Kafka/RabbitMQ just to
fan out to a handful of local observers.

If multiple API instances are later deployed, PostgreSQL notifications can
wake each instance's listener, but connection ownership, broadcast semantics,
and connection limits need a deliberate design. Measure host headroom and
database connection use first; only introduce a separate broker if measured
scale or multi-host delivery requires one.

## Resource and deployment fit

The documented target is EC2 `t3a.medium` with 2 vCPU/4 GiB RAM and PostgreSQL
on the same host as separate coordinator/worker/API processes. This is a
resource-constrained, burstable instance class, not an unlimited streaming
tier. The currently reviewed CloudFormation template uses standard CPU-credit
mode, which throttles burst performance back to baseline when the credit
balance is exhausted. There are no concurrent viewer or stream load
measurements in this audit, so numeric capacity claims would be speculative.

The current implementation scales database queries approximately linearly
with active SSE connections (about one query/connection/second), in addition
to one server thread per connection. A single listener reduces database
polling to event wake-ups and a single ordered catch-up query per change batch.
The fan-out still costs per-client network and memory. Track open streams,
queued bytes, event lag, listener health, PostgreSQL connections/query rate,
CPU credits, and memory before increasing concurrency.

For NGINX, disable response buffering for SSE and configure a read timeout
longer than the heartbeat interval; send periodic keepalive comments. Ensure
TLS and proxy idle timeouts are compatible. With a cross-origin frontend,
configure exact CORS origins; same-origin proxy paths are simpler. SSE
authentication, if needed, should use same-origin secure cookies or a
deliberate fetch-based streaming client, since native `EventSource` does not
offer a general custom request-header interface.

## External references

- [MDN: Using server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)
- [MDN: WebSocket API](https://developer.mozilla.org/en-US/docs/Web/API/WebSockets_API)
- [PostgreSQL 15: NOTIFY](https://www.postgresql.org/docs/15/sql-notify.html)
- [PostgreSQL 15: LISTEN](https://www.postgresql.org/docs/15/sql-listen.html)
- [NGINX: proxy buffering](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_buffering)
- [AWS EC2: burstable performance instances](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-performance-instances.html)
