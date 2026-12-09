# Runtime setup and operator guide

This guide covers the PostgreSQL-backed runtime code and generic operator
procedures. The current EC2 deployment and its exact verified configuration are
recorded in [Project Memory and Handoff](./PROJECT_MEMORY_AND_HANDOFF.md).
The basketball rules remain incomplete. Use a disposable world or database for
recovery tests; do not use the sample fixture-update SQL against production.

## What runs

- `basketball-sim-world`: advances persisted world time, initializes the league
  if absent, and requeues expired fixture-start claims.
- `basketball-sim-worker`: claims due fixtures and advances one possession of
  one match per scheduled step.
- `basketball-sim-api`: read-only JSON and Server-Sent Events observer on
  `127.0.0.1:8080` by default.
- PostgreSQL: authoritative world, fixture, match checkpoint, ordered event,
  live box-score and standings storage.

The worker commits each possession's generated events, checkpoint and live
box-score projection in one transaction. A restarted worker restores its
snapshot and PRNG state. A worker does not need a browser, API request, broker
or external sports feed to progress the world.

`BASKETBALL_SIM_TIME_SCALE=1` is the code's approximate game-clock-to-wall-clock
mapping, not broadcast-time accurate: timeouts, intermissions, reviews and full
stoppage modeling are not implemented. The deployed EC2 services were verified
with `BASKETBALL_SIM_TIME_SCALE=60`, which is accelerated and differs from the
intended real-world-paced product direction. Check the project memory before
changing this production value.

## PostgreSQL and application setup

The runtime has no SQLite mode. Set `BASKETBALL_SIM_DATABASE_URL` to a
PostgreSQL connection string with a dedicated role. Do not put credentials in
Git or shell history. On a PostgreSQL host, an operator can create the role
without putting its password in a command argument:

```bash
sudo -u postgres createuser --login basketball_sim
sudo -u postgres createdb --owner=basketball_sim basketball_sim
sudo -u postgres psql -c '\password basketball_sim'
```

On the target host, first verify that the chosen PostgreSQL server package and
service are available for its OS release. Do not copy a PostgreSQL package name
from a different distribution without checking the package repository.

Install the project using CPython 3.12-3.14 and the PostgreSQL driver:

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install .
export BASKETBALL_SIM_DATABASE_URL='postgresql://basketball_sim@127.0.0.1:5432/basketball_sim'
```

The DSN above uses PostgreSQL's password prompt/credential mechanisms only if
configured on that host. Supply credentials through a protected environment
file or service credential provider; do not paste a real password into this
example.

Initialize the schema and generated fictional league. Initialization is
idempotent and holds a PostgreSQL advisory lock while creating the first season:

```bash
basketball-sim-init
```

Then start the coordinator:

```bash
basketball-sim-world
```

Stop it with Ctrl+C for a foreground smoke test. To run the worker and observer
in separate terminals:

```bash
basketball-sim-worker
basketball-sim-api
```

## Observation endpoints

- `GET /health` - process liveness.
- `GET /ready` - database, coordinator heartbeat and recent worker readiness.
- `GET /api/world` - world time and fixture/match counts.
- `GET /api/fixtures?status=scheduled&limit=100` - scheduled fixtures.
- `GET /api/matches?status=running&limit=100` - active match summaries.
- `GET /api/standings` - completed-result standings.
- `GET /api/teams` and `/api/teams/{team_id}` - team records and roster profiles.
- `GET /api/players?limit=500` and `/api/players/{player_id}` - imported
  player profiles/history and simulated recent box scores.
- `GET /api/matches/{match_id}` - authoritative match state.
- `GET /api/matches/{match_id}/players` - live/final box scores.
- `GET /api/matches/{match_id}/events?after=0&limit=200` - ordered event replay.
- `GET /api/events?match_id={match_id}&after=0&limit=200` - same event query
  via the match ID query parameter.
- `GET /api/matches/{match_id}/events?stream=1&after=0` - SSE prototype.
  It polls PostgreSQL once per second per connection and does not yet honor
  `Last-Event-ID`; `after` must be supplied as a query cursor.

The API binds to loopback by default. It implements read-only GET handlers;
that is not a public-access policy. The API currently has no authentication,
authorization, CORS allowlist, or rate limiting, and some read responses
contain internal or source-derived fields. Review
[API Security & Access-Control Review](./api-security-review.md) before any
remote exposure. Put a separately secured HTTPS reverse proxy in front of it;
do not expose PostgreSQL.

See the complete source-verified [Observer API Reference](./api-reference.md)
and the proposed [Real-Time Streaming Architecture](./realtime-streaming-architecture.md).

## Controlled first-match smoke test

The generated season is scheduled in the future. For a test database only,
make one fixture due after world initialization:

```sql
UPDATE fixtures
SET tipoff_utc = now() - interval '1 minute'
WHERE id = (
  SELECT id FROM fixtures
  WHERE status = 'scheduled'
  ORDER BY tipoff_utc
  LIMIT 1
);
```

Then start the worker. Check `/api/matches?status=running`, fetch its events,
and verify that `event_sequence` increases across possession checkpoints.
When the game ends, compare `home_points`/`away_points` with scoring events and
the player box scores. The current rules model is a prototype and should not be
treated as official NBA adjudication.

## systemd deployment templates

The files under `infra/systemd/` are templates. After creating the service
account, installing the project in `/opt/basketball-sim`, and securely writing
`/etc/basketball-sim/world.env`, an operator may install and start them:

```bash
sudo useradd --system --home-dir /var/lib/basketball-sim \
  --create-home --shell /usr/sbin/nologin basketball-sim
sudo install -d -o root -g basketball-sim -m 0750 /etc/basketball-sim
sudo install -d -o basketball-sim -g basketball-sim -m 0750 /opt/basketball-sim
sudo install -d -o basketball-sim -g basketball-sim -m 0750 /var/lib/basketball-sim
git clone https://github.com/Hacktod20/basketball-sim.git /tmp/basketball-sim
sudo cp -a /tmp/basketball-sim/. /opt/basketball-sim/
sudo chown -R basketball-sim:basketball-sim /opt/basketball-sim
sudo -u basketball-sim python3.12 -m venv /opt/basketball-sim/.venv
sudo -u basketball-sim /opt/basketball-sim/.venv/bin/pip install /opt/basketball-sim
sudo install -d -m 0750 /etc/basketball-sim
sudoedit /etc/basketball-sim/world.env
sudo chown root:basketball-sim /etc/basketball-sim/world.env
sudo chmod 0640 /etc/basketball-sim/world.env
sudo install -m 0644 infra/systemd/basketball-sim-world.service /etc/systemd/system/
sudo install -m 0644 infra/systemd/basketball-sim-worker@.service /etc/systemd/system/
sudo install -m 0644 infra/systemd/basketball-sim-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now basketball-sim-world
sudo systemctl enable --now basketball-sim-worker@1
sudo systemctl enable --now basketball-sim-api
```

### Updating an installed deployment

The systemd entrypoints use the package installed in `.venv`; updating the
source checkout alone does not update the running application package. After
reviewing the target branch and confirming the checkout is clean:

```bash
sudo -u basketball_sim \
  git -C /opt/basketball-sim pull --ff-only origin main
sudo /opt/basketball-sim/.venv/bin/pip install --no-deps /opt/basketball-sim
sudo systemctl restart basketball-sim-world basketball-sim-worker@1 \
  basketball-sim-api
```

Match state and events are checkpointed in PostgreSQL at possession
transitions. Do not clear runtime tables as part of an ordinary code update;
take and verify a database backup before schema or production-data changes.

Inspect and stop:

```bash
systemctl status basketball-sim-world basketball-sim-worker@1 basketball-sim-api
journalctl -u basketball-sim-world -f
sudo systemctl stop basketball-sim-worker@1 basketball-sim-world
```

Do not install these units before verifying the target's Python and PostgreSQL
versions, database authentication, disk space and service-user permissions.
Start with one worker; increase worker count only after concurrency and
recovery have been measured.

## Current implementation boundary

Possession transitions and state/event commits are resumable and leased. The
deployed spatial engine advances 2D kinematic player/ball state in fixed
100-ms internal ticks and includes simplified screens, drives, passes, shot
contests, rebounds, fatigue and fouls. These mechanics are not a complete
physical or NBA rules model and are not calibrated to NBA accuracy. Team-foul
bonus rules, injuries, complete clock/violation handling, and postseason
progression remain incomplete. The 30-team schedule is generated-format data,
not the official NBA schedule. See the project memory for the scope of
recovery tests; an active-match machine-reboot recovery and database restore
have not been verified.
