# Basketball Sim — Match Engine and Basketball State Model

**Status:** Active engine direction
**Purpose:** Define how a game becomes a coherent sequence of basketball events,
not a score selected at tip-off and revealed afterward.

**Current implementation boundary:** The autonomous worker now uses
`match-spatial-0.1.0`, a deterministic 2D kinematic model with fixed 100 ms
internal steps. It moves player bodies on a 94 by 50 foot court and the ball
through passes and shot flight; screens, drives, defender proximity, shot
contests and rebound locations affect outcomes. The earlier
`match-prototype-0.3.0` possession model remains available as a comparison.
Both models still use generated development profiles and simplified rules.
Neither is calibrated or validated as NBA-accurate, and the spatial model is
not a complete biomechanics, collision, tactics, officiating or injury model.
Real player data has not been imported.

## 1. Engine objective

The match engine takes immutable match inputs and current state, advances
basketball by a legal action or rule transition, and returns new state plus
zero or more ordered events:

```text
(immutable inputs, current state)
          -> legal decision/action
          -> rule resolution
          -> event(s) and updated state
```

The authoritative score and player/team box scores are consequences of those
events. No separate score generator exists.

Version every input that can change results:

- Engine/model version.
- Competition ruleset version.
- Competition format version.
- Team/player roster and attribute snapshot version.
- Tactical profile version.
- Random seed and generator implementation/version.

## 2. Initial spatial simulation fidelity

The initial runtime model uses **2D court coordinates, fixed-step kinematics,
and discrete basketball/rule events**. One simulation tick is 100 ms of game
time; it integrates player position and velocity, resolves body overlap, and
updates the ball. Tactical choices and adjudication happen at event/phase
boundaries rather than forcing every world subsystem to run continuously.

The model uses its own small kinematic integrator instead of a rigid-body
library. Players are controlled agents whose destinations and acceleration
matter more than unconstrained physical objects. Simple body separation and
screen obstruction are sufficient to test spacing, pursuit, pass lanes and
contests; a general-purpose physics dependency is not justified until measured
behavior requires it.

This is a deliberate stepping stone, not a claim that the current model
captures NBA-quality footwork or tactics. The court is in feet and movement is
authoritative simulation state, but movement control, ball flight, contact,
and shot/rebound outcome models remain simplified. Add more fidelity only with
measurable acceptance tests and versioned model changes.

### Decision/action hierarchy

```text
Game
  -> period / overtime
    -> possession
      -> transition or half-court setup
        -> choose tactical action
          -> resolve pass / drive / screen / post / shot / reset
            -> foul, turnover, shot outcome, or violation
              -> free throws or rebound
                -> retain or change possession
```

Candidate first-version actions:

- Advance in transition.
- Establish half-court offense.
- Pick-and-roll.
- Isolation.
- Drive.
- Post-up.
- Off-ball cut or screen action.
- Pass / kick-out / reset.
- Two-point attempt or three-point attempt.
- Intentional late-game foul, timeout, and clock-management decisions.

Not every action needs to be a public event. Store the causal internal
sequence needed to reproduce and validate the game; publish a readable subset.

## 3. Authoritative game state

At minimum, a restorable state includes:

```text
match_id
status
period_number and period_kind
game_clock_remaining_ms
shot_clock_remaining_ms
score by team
possession_id, possessing_team_id, phase, ball_handler_id
frontcourt/shot-clock rule state
five active players per team
players on bench, minutes, personal fouls, disqualification and fatigue
team fouls for the current period
timeouts remaining
pending free-throw sequence, if any
alternating-possession / jump-ball state required by rules
team and player statistical counters
event_sequence
PRNG state or a rigorously replayable draw cursor
last processed simulation time / wall-clock checkpoint
```

Keep `game_clock_remaining_ms` and `shot_clock_remaining_ms` distinct from
wall-clock time. A whistle, timeout, dead ball, or period break can stop or
change clocks independently.

## 4. State transitions and rules resolution

Use a pure transition boundary where practical:

```python
transition = step_match(
    match_inputs=immutable_inputs,
    state=current_state,
    random_source=seeded_random_source,
)
```

`transition` returns a new state, generated domain events, and the simulation
time consumed. Database writes, network delivery, and UI formatting belong
outside this function.

Separate the following responsibilities:

1. **Action selection:** choose a plausible action from tactics, players, and
   context.
2. **Outcome model:** estimate conditional outcome chances, then sample the
   result.
3. **Rules adjudication:** validate clocks, scoring value, fouls, violations,
   possession, and restart.
4. **Accounting:** apply scoring and statistics from the resolved events.
5. **Scheduling:** map consumed simulation time to wall-clock time and decide
   when to persist/emit.

The rules layer is an adapter to a versioned rules profile. It is not a general
claims-of-perfect-officiating model. Edge cases should be specified and tested
from the [current NBA rules](https://official.nba.com/rulebook/) before they
are implemented.

### Example: missed field goal

```text
SHOT_ATTEMPTED (shooter, value, zone, contest, shot type)
  -> update FGA and 2PA or 3PA
  -> resolve block/foul/miss/make
  -> if missed, create a rebound opportunity
  -> choose offensive or defensive rebounder
  -> offensive rebound: retain possession and apply correct shot-clock reset
  -> defensive rebound: end old possession and start opponent possession
```

A block is not automatically a turnover. A missed shot is not automatically a
change of possession. These outcomes must follow the actual rebound and rules
events.

### Example: shooting foul

Represent a shooting foul and the resulting sequence as linked events:

```text
FOUL_CALLED (fouler, shooter, foul classification, shot context)
FREE_THROW_SEQUENCE_AWARDED (count, shooter, reason)
FREE_THROW_ATTEMPTED
FREE_THROW_MADE or FREE_THROW_MISSED
... one attempt event per attempt ...
REBOUND or possession restart as applicable
```

Handle an and-one as a made field goal plus the appropriate additional attempt.
Do not award a final score bump without a corresponding scoring event.

## 5. Player, team, and tactical inputs

Avoid one overall rating as the sole input. Begin with a small, explainable
attribute set that has a direct role in the model:

- Close finishing, midrange shooting, three-point shooting, free throws.
- Ball handling, passing, decision making.
- Offensive and defensive rebounding.
- Perimeter defense, interior defense, steals, blocks.
- Speed, strength, stamina.

Team profiles should express tendencies, not guaranteed outputs:

- Pace and transition frequency.
- Three-point, rim, midrange, and post-up attempt tendencies.
- Pick-and-roll, isolation, and ball-movement tendencies.
- Offensive-rebound aggressiveness.
- Defensive scheme/pressure/switching tendencies.

The chosen lineup and opponent response matter. The same shooter should not
have one fixed make probability for all three-pointers: region, shot type,
contest, passer/action context, fatigue, and game situation can all matter.

Keep model variables interpretable and loggable. Do not tune a large hidden
parameter set before a simple baseline is measurable.

## 6. Probability and calibration policy

Uncertainty is necessary, but it is conditional on the basketball state.
Conceptually:

```text
P(outcome) = model(
  action, player skill, defender/matchup, region, tactics,
  fatigue, score, period, game clock, shot clock, foul context
)
```

This is a design shape, not an official NBA formula. Do not insert plausible-
sounding percentages without a documented source or calibration process.

Calibrate in layers:

1. Possessions and pace.
2. Action/shot selection by region and shot type.
3. Shooting outcomes.
4. Turnovers, fouls, free throws, blocks, and rebounds.
5. Player usage and team-style differences.
6. Fatigue, game state, close-game behavior, and overtime.

Use a calibration sample and a separate holdout sample. Compare distributions
over large sets of seeded games, not one match or just league means. If
historical data cannot legally be used, use fictional profiles and clearly
label the output as a designed simulation rather than a statistical replica of
the NBA.

The [NBA statistics terms](https://www.nba.com/termsofuse) impose use
restrictions; source-data permission must be resolved separately from technical
availability.

## 7. Time and action progression

Game-clock progression is event/action based, while the world itself follows
real wall-clock time:

- Actions consume modeled game time and elapsed wall-clock time.
- Dead-ball intervals, timeouts, reviews, and intermissions consume wall-clock
  time without necessarily advancing the game clock.
- Persist scheduled tip-off in UTC and preserve venue timezone for schedule
  generation and display.
- Calibrate elapsed action/stoppage durations separately from the NBA game
  clock. Do not apply a speed multiplier to make games finish sooner.
- A shot released before period expiration may have a result after the game
  clock reaches zero; model the applicable end-of-period rule.
- The game clock and shot clock must not be allowed to contradict each other.

The engine should expose a deterministic `advance_to(world_time)` or bounded
`step()` interface and return both game-clock changes and elapsed wall time.
The persistent runtime owns waiting and dispatch; the engine does not sleep or
depend on a browser heartbeat. If a worker misses its world-time target, surface
lag and use an explicit recovery policy rather than silently skipping events.

For fast calibration, provide an offline runner that simulates many games as
fast as possible using the same engine and input format as the live runtime.
Never use an alternate “fast simulation” outcome algorithm.

## 8. Event contract

Each persisted event should contain:

```json
{
  "match_id": "match-id",
  "sequence": 125,
  "event_id": "stable-id",
  "schema_version": 1,
  "engine_version": "engine-version",
  "ruleset_version": "nba-2026-27",
  "period": 3,
  "game_clock_remaining_ms": 425000,
  "possession_id": "possession-id",
  "event_type": "SHOT_MADE",
  "team_id": "home-team",
  "player_id": "shooter-id",
  "related_event_id": null,
  "details": {
    "points": 3,
    "shot_value": 3,
    "zone": "right_wing",
    "shot_type": "catch_and_shoot",
    "assisted_by_player_id": "passer-id"
  }
}
```

This is a proposed Basketball Sim contract, not an official league schema.
Store game-clock remaining time so the meaning is unambiguous. Multiple events
may share the same displayed clock; sequence, not timestamp, determines order.

Candidate event classes:

- Game/period start/end, timeout, substitution.
- Possession start/end/change.
- Action selected/started/resolved (internal detail can be separate).
- Shot attempted/made/missed/blocked.
- Foul, violation, free-throw award/attempt/make/miss.
- Rebound, turnover, steal, assist.
- Overtime started, final result committed.

Make the event type set explicit and versioned. Do not store arbitrary strings
without validation.

## 9. Statistics accounting

Statistics are effects of validated events. Prefer applying a resolved
transaction to score and stat counters atomically.

Core reconciliation checks:

```text
team points = sum of that team's scoring-event points
player points = 2 * 2PM + 3 * 3PM + FTM
FGM = 2PM + 3PM
FGA = 2PA + 3PA
REB = OREB + DREB (plus separately tracked team rebounds, if applicable)
team points = sum of player points plus any explicitly modeled team points
```

No assist without an eligible made field goal. No rebound without an eligible
miss/rebound opportunity. No shot attempt without a legal active shooter.
Simulator assist attribution must be an explicit, deterministic policy; it
should not be represented as official scorer judgment unless that judgment is
actually modeled.

Derived percentages should be `null` when the denominator is zero. Possessions
should be counted directly by the engine; box-score possession formulas are
estimates and are better used for validation.

## 10. Determinism

A replayable match is identified by:

```text
match seed
+ engine version
+ PRNG implementation/version
+ ruleset version
+ immutable roster/ratings/tactics snapshot
+ simulation input schema version
```

Persist either the full PRNG state at each checkpoint or enough deterministic
draw-stream state to resume exactly. A seed alone is insufficient if replay
starts midway through a match.

Use a separate deterministic random stream per match; the proposed baseline is
NumPy Philox with its key/counter or complete generator state persisted at
snapshots. Pin the runtime and generator version. Never let worker scheduling
order or a process-global random stream influence a match.

For a fixed state and inputs, transition results must be identical. Database
IDs or wall-clock timestamps must not influence simulation choices. Any
administrative correction creates an explicit new audited input/revision; it
must not silently mutate the inputs of a completed game.

## 11. First engine acceptance criteria

- No final score exists before scoring events occur.
- Each legal attempt scores exactly 0, 1, 2, or 3 according to its event and
  rule context.
- Possession changes only for a valid rule/event cause.
- Exactly five eligible players are on court per active team, subject to the
  exact NBA emergency-player provisions once implemented.
- Shot clock, game clock, period, team fouls, and player fouls follow the
  selected ruleset.
- Free-throw attempts are individual, ordered events.
- A missed shot resolves to a valid rebound or applicable dead-ball restart.
- The exact same immutable input and seed replay to the same event sequence and
  final state.
- Every completed game passes score/stat/event reconciliation.

## 12. Spatial engine progression

The first spatial release has a versioned, JSON-restorable court state and
fixed-step movement for all active players. It includes a pick-and-roll setup,
drive, pressure-based pass choice, pass-lane interception, distance-based shot
contest, and location-based rebound competition. The existing event store and
worker checkpoint flow remain authoritative; old prototype snapshots continue
to resume through their recorded engine version.

The following are explicitly not complete and must not be inferred from the
presence of spatial coordinates:

- continuous tactical replanning, off-ball playbooks, switches and coordinated
  help-defense logic;
- ball spin, dribbling control, airborne player trajectories or calibrated
  rigid-body collisions;
- non-shooting foul classes, blocks, violations beyond the shot clock,
  possession-arrow/jump-ball rules, timeouts, reviews, and full period/clock
  edge cases;
- injury risk, player-specific physical measurements, development, or sourced
  player data;
- calibrated NBA distributions or a statistically validated season.

Each addition should introduce a state transition and focused tests, not only
an event label. Calibration and lawful source-data selection remain separate
workstreams.
