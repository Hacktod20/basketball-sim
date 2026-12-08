"""Deterministic, event-producing prototype for one basketball match.

This model is an engine scaffold, not a fully audited NBA rules implementation
or a statistically calibrated representation of real NBA players.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import asdict, dataclass
from enum import StrEnum

ENGINE_VERSION = "match-prototype-0.3.0"
PROTOTYPE_RULESET = "nba-format-prototype-2026-27-v1"
PERSONAL_FOUL_LIMIT = 6

type DetailValue = str | int | float | bool | None


class EventType(StrEnum):
    GAME_STARTED = "GAME_STARTED"
    PERIOD_STARTED = "PERIOD_STARTED"
    PERIOD_ENDED = "PERIOD_ENDED"
    POSSESSION_STARTED = "POSSESSION_STARTED"
    ACTION_CHOSEN = "ACTION_CHOSEN"
    SCREEN_SET = "SCREEN_SET"
    DRIVE_STARTED = "DRIVE_STARTED"
    PLAYER_CONTACT = "PLAYER_CONTACT"
    PASS_ATTEMPTED = "PASS_ATTEMPTED"
    PASS_COMPLETED = "PASS_COMPLETED"
    PASS_INTERCEPTED = "PASS_INTERCEPTED"
    TURNOVER = "TURNOVER"
    SHOT_ATTEMPTED = "SHOT_ATTEMPTED"
    SHOT_CONTESTED = "SHOT_CONTESTED"
    SHOT_MADE = "SHOT_MADE"
    SHOT_MISSED = "SHOT_MISSED"
    FOUL_CALLED = "FOUL_CALLED"
    FOUL_LIMIT_EXCEPTION = "FOUL_LIMIT_EXCEPTION"
    PLAYER_FOULED_OUT = "PLAYER_FOULED_OUT"
    ASSIST_RECORDED = "ASSIST_RECORDED"
    FREE_THROW_SEQUENCE_AWARDED = "FREE_THROW_SEQUENCE_AWARDED"
    FREE_THROW_ATTEMPTED = "FREE_THROW_ATTEMPTED"
    FREE_THROW_MADE = "FREE_THROW_MADE"
    FREE_THROW_MISSED = "FREE_THROW_MISSED"
    REBOUND = "REBOUND"
    SUBSTITUTION = "SUBSTITUTION"
    POSSESSION_ENDED = "POSSESSION_ENDED"
    OVERTIME_STARTED = "OVERTIME_STARTED"
    GAME_FINAL = "GAME_FINAL"


@dataclass(frozen=True, slots=True)
class PlayerProfile:
    id: str
    name: str
    rim_shooting: int
    midrange_shooting: int
    three_point_shooting: int
    free_throw_shooting: int
    ball_handling: int
    passing: int
    offensive_rebounding: int
    defensive_rebounding: int
    defense: int
    usage: int = 50
    stamina: int = 70
    decision_making: int = 50
    offensive_awareness: int = 50
    defensive_awareness: int = 50
    perimeter_defense: int = 50
    interior_defense: int = 50
    steal: int = 50
    shot_block: int = 50
    strength: int = 50
    speed: int = 50
    acceleration: int = 50
    height_inches: int | None = None
    weight_pounds: int | None = None
    wingspan_inches: float | None = None
    position: str | None = None
    available: bool = True
    two_way: bool = False

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.name.strip():
            raise ValueError("player id and name must not be blank")
        for field_name in (
            "rim_shooting",
            "midrange_shooting",
            "three_point_shooting",
            "free_throw_shooting",
            "ball_handling",
            "passing",
            "offensive_rebounding",
            "defensive_rebounding",
            "defense",
            "usage",
            "stamina",
            "decision_making",
            "offensive_awareness",
            "defensive_awareness",
            "perimeter_defense",
            "interior_defense",
            "steal",
            "shot_block",
            "strength",
            "speed",
            "acceleration",
        ):
            value = getattr(self, field_name)
            if not 0 <= value <= 100:
                raise ValueError(f"{field_name} must be between 0 and 100")


@dataclass(frozen=True, slots=True)
class TeamProfile:
    id: str
    display_name: str
    players: tuple[PlayerProfile, ...]
    starting_five_ids: tuple[str, ...]
    three_point_tendency: int = 36

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.display_name.strip():
            raise ValueError("team id and display name must not be blank")
        if len(self.players) < 5:
            raise ValueError("a team profile must provide at least five players")
        player_ids = [player.id for player in self.players]
        if len(player_ids) != len(set(player_ids)):
            raise ValueError("player ids must be unique within a team")
        if len(self.starting_five_ids) != 5 or len(set(self.starting_five_ids)) != 5:
            raise ValueError("a team profile must name exactly five unique starters")
        if not set(self.starting_five_ids).issubset(player_ids):
            raise ValueError("all starting players must be on the team roster")
        if sum(player.usage for player in self.active_players) == 0:
            raise ValueError("at least one player must have nonzero usage")
        if not 0 <= self.three_point_tendency <= 100:
            raise ValueError("three_point_tendency must be between 0 and 100")

    @property
    def active_players(self) -> tuple[PlayerProfile, ...]:
        players_by_id = {player.id: player for player in self.players}
        return tuple(players_by_id[player_id] for player_id in self.starting_five_ids)


@dataclass(frozen=True, slots=True)
class MatchInputs:
    match_id: str
    home: TeamProfile
    away: TeamProfile
    seed: int
    regulation_period_seconds: int = 12 * 60
    overtime_period_seconds: int = 5 * 60
    shot_clock_seconds: int = 24
    ruleset_version: str = PROTOTYPE_RULESET

    def __post_init__(self) -> None:
        if not self.match_id.strip():
            raise ValueError("match_id must not be blank")
        if self.home.id == self.away.id:
            raise ValueError("home and away team ids must differ")
        all_player_ids = [player.id for team in (self.home, self.away) for player in team.players]
        if len(all_player_ids) != len(set(all_player_ids)):
            raise ValueError("player ids must be unique across both teams")
        if self.regulation_period_seconds <= 0 or self.overtime_period_seconds <= 0:
            raise ValueError("period lengths must be positive")
        if self.shot_clock_seconds <= 0:
            raise ValueError("shot clock must be positive")
        if not self.ruleset_version.strip():
            raise ValueError("ruleset_version must not be blank")


@dataclass(frozen=True, slots=True)
class MatchEvent:
    match_id: str
    sequence: int
    event_id: str
    event_type: EventType
    period: int
    game_clock_remaining_seconds: int
    team_id: str | None = None
    player_id: str | None = None
    points: int = 0
    details: tuple[tuple[str, DetailValue], ...] = ()


@dataclass(frozen=True, slots=True)
class PlayerBoxScore:
    player_id: str
    team_id: str
    points: int = 0
    field_goals_made: int = 0
    field_goals_attempted: int = 0
    three_pointers_made: int = 0
    three_pointers_attempted: int = 0
    free_throws_made: int = 0
    free_throws_attempted: int = 0
    rebounds: int = 0
    assists: int = 0
    turnovers: int = 0
    minutes_seconds: int = 0
    personal_fouls: int = 0


@dataclass(frozen=True, slots=True)
class MatchResult:
    match_id: str
    home_team_id: str
    away_team_id: str
    home_points: int
    away_points: int
    periods_played: int
    engine_version: str
    ruleset_version: str
    events: tuple[MatchEvent, ...]
    player_box_scores: tuple[PlayerBoxScore, ...]


@dataclass(frozen=True, slots=True)
class MatchProgress:
    match_id: str
    period: int
    game_clock_remaining_seconds: int
    home_points: int
    away_points: int
    event_sequence: int
    complete: bool
    events: tuple[MatchEvent, ...]
    player_box_scores: tuple[PlayerBoxScore, ...]
    game_seconds_elapsed: int


@dataclass(slots=True)
class _MutableBoxScore:
    points: int = 0
    field_goals_made: int = 0
    field_goals_attempted: int = 0
    three_pointers_made: int = 0
    three_pointers_attempted: int = 0
    free_throws_made: int = 0
    free_throws_attempted: int = 0
    rebounds: int = 0
    assists: int = 0
    turnovers: int = 0
    minutes_seconds: int = 0
    personal_fouls: int = 0


class _MatchRunner:
    engine_version = ENGINE_VERSION
    snapshot_schema_version = 3

    def __init__(self, inputs: MatchInputs) -> None:
        self.inputs = inputs
        self.rng = random.Random(inputs.seed)
        self.events: list[MatchEvent] = []
        self.home_score = 0
        self.away_score = 0
        self.period = 0
        self.clock = 0
        self.possession_index = 0
        self.event_sequence = 0
        self.offense_id = inputs.home.id
        self.started = False
        self.finished = False
        self.player_stats = {
            player.id: _MutableBoxScore()
            for team in (inputs.home, inputs.away)
            for player in team.players
        }
        self.players_by_id = {
            player.id: player
            for team in (inputs.home, inputs.away)
            for player in team.players
        }
        self.team_for_player = {
            player.id: team.id
            for team in (inputs.home, inputs.away)
            for player in team.players
        }
        self.active_lineups = {
            team.id: list(team.starting_five_ids)
            for team in (inputs.home, inputs.away)
        }
        self.player_fatigue = {player_id: 0.0 for player_id in self.player_stats}
        self.disqualified_players: set[str] = set()

    def emit(
        self,
        event_type: EventType,
        *,
        team_id: str | None = None,
        player_id: str | None = None,
        points: int = 0,
        **details: DetailValue,
    ) -> None:
        sequence = self.event_sequence + 1
        event_id = hashlib.sha256(
            f"{self.inputs.match_id}|{sequence}|{event_type.value}".encode()
        ).hexdigest()
        self.events.append(
            MatchEvent(
                match_id=self.inputs.match_id,
                sequence=sequence,
                event_id=event_id,
                event_type=event_type,
                period=self.period,
                game_clock_remaining_seconds=self.clock,
                team_id=team_id,
                player_id=player_id,
                points=points,
                details=tuple(sorted(details.items())),
            )
        )
        self.event_sequence = sequence

    def add_points(self, team_id: str, player_id: str, points: int) -> None:
        self.player_stats[player_id].points += points
        if team_id == self.inputs.home.id:
            self.home_score += points
        else:
            self.away_score += points

    def current_score(self, team_id: str) -> int:
        return self.home_score if team_id == self.inputs.home.id else self.away_score

    def begin(self) -> None:
        if self.started:
            return
        self.emit(EventType.GAME_STARTED, ruleset_version=self.inputs.ruleset_version)
        self.period = 1
        self.clock = self.inputs.regulation_period_seconds
        self.offense_id = self.inputs.home.id
        self.started = True
        self.emit(EventType.PERIOD_STARTED, period_kind="regulation")

    def advance(self, max_possessions: int = 1) -> MatchProgress:
        if max_possessions < 1:
            raise ValueError("max_possessions must be positive")
        start = len(self.events)
        if not self.started:
            self.begin()
        processed = 0
        game_seconds_elapsed = 0
        while processed < max_possessions and not self.finished:
            if self.clock <= 0:
                self.emit(EventType.PERIOD_ENDED)
                if self.period >= 4 and self.home_score != self.away_score:
                    self._finish()
                    break
                self.period += 1
                if self.period > 4:
                    self.offense_id = (
                        self.inputs.home.id if self.period % 2 == 1 else self.inputs.away.id
                    )
                    self.emit(EventType.OVERTIME_STARTED)
                self.clock = (
                    self.inputs.regulation_period_seconds
                    if self.period <= 4
                    else self.inputs.overtime_period_seconds
                )
                self.emit(
                    EventType.PERIOD_STARTED,
                    period_kind="regulation" if self.period <= 4 else "overtime",
                )
                continue
            clock_before = self.clock
            self.offense_id = self._simulate_possession(self.offense_id)
            game_seconds_elapsed += max(0, clock_before - self.clock)
            processed += 1
        return MatchProgress(
            match_id=self.inputs.match_id,
            period=self.period,
            game_clock_remaining_seconds=self.clock,
            home_points=self.home_score,
            away_points=self.away_score,
            event_sequence=self.event_sequence,
            complete=self.finished,
            events=tuple(self.events[start:]),
            player_box_scores=self._box_scores(),
            game_seconds_elapsed=game_seconds_elapsed,
        )

    def _finish(self) -> None:
        self.emit(
            EventType.GAME_FINAL,
            home_points=self.home_score,
            away_points=self.away_score,
        )
        self.finished = True

    def result(self, events: tuple[MatchEvent, ...] | None = None) -> MatchResult:
        if not self.finished:
            raise RuntimeError("match is not complete")
        return MatchResult(
            match_id=self.inputs.match_id,
            home_team_id=self.inputs.home.id,
            away_team_id=self.inputs.away.id,
            home_points=self.home_score,
            away_points=self.away_score,
            periods_played=self.period,
            engine_version=self.engine_version,
            ruleset_version=self.inputs.ruleset_version,
            events=tuple(self.events) if events is None else events,
            player_box_scores=self._box_scores(),
        )

    def snapshot(self) -> dict[str, object]:
        state: dict[str, object] = {
            "snapshot_schema_version": self.snapshot_schema_version,
            "engine_version": self.engine_version,
            "ruleset_version": self.inputs.ruleset_version,
            "match_id": self.inputs.match_id,
            "started": self.started,
            "finished": self.finished,
            "period": self.period,
            "clock": self.clock,
            "offense_id": self.offense_id,
            "home_score": self.home_score,
            "away_score": self.away_score,
            "possession_index": self.possession_index,
            "event_sequence": self.event_sequence,
            "rng_state": _nested_lists(self.rng.getstate()),
            "prng_state_version": self.rng.getstate()[0],
            "active_lineups": {
                team_id: player_ids.copy()
                for team_id, player_ids in self.active_lineups.items()
            },
            "player_fatigue": self.player_fatigue.copy(),
            "disqualified_players": sorted(self.disqualified_players),
            "player_stats": {
                player_id: asdict(stats) for player_id, stats in self.player_stats.items()
            },
        }
        state["checksum"] = hashlib.sha256(
            json.dumps(state, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return state

    def restore(self, snapshot: dict[str, object]) -> None:
        expected_checksum = snapshot.get("checksum")
        state = {key: value for key, value in snapshot.items() if key != "checksum"}
        checksum = hashlib.sha256(
            json.dumps(state, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        if expected_checksum != checksum:
            raise ValueError("snapshot checksum is invalid")
        snapshot_version = snapshot.get("snapshot_schema_version")
        previous_engine = snapshot.get("engine_version") == "match-prototype-0.2.0"
        if snapshot_version == 2 and previous_engine:
            pass
        elif (
            snapshot_version != self.snapshot_schema_version
            or snapshot.get("engine_version") != self.engine_version
        ):
            raise ValueError("unsupported snapshot schema version")
        if snapshot.get("ruleset_version") != self.inputs.ruleset_version:
            raise ValueError("snapshot ruleset version does not match the inputs")
        if snapshot.get("prng_state_version") != self.rng.getstate()[0]:
            raise ValueError("snapshot random-generator state version is unsupported")
        if snapshot.get("match_id") != self.inputs.match_id:
            raise ValueError("snapshot match_id does not match the inputs")
        started = snapshot.get("started")
        finished = snapshot.get("finished")
        offense_id = snapshot.get("offense_id")
        if not isinstance(started, bool) or not isinstance(finished, bool):
            raise ValueError("snapshot match status is invalid")
        if not isinstance(offense_id, str):
            raise ValueError("snapshot possessing team is invalid")
        self.started = started
        self.finished = finished
        self.period = _snapshot_int(snapshot, "period")
        self.clock = _snapshot_int(snapshot, "clock")
        self.offense_id = offense_id
        if self.offense_id not in (self.inputs.home.id, self.inputs.away.id):
            raise ValueError("snapshot has an unknown possessing team")
        self.home_score = _snapshot_int(snapshot, "home_score")
        self.away_score = _snapshot_int(snapshot, "away_score")
        self.possession_index = _snapshot_int(snapshot, "possession_index")
        self.event_sequence = _snapshot_int(snapshot, "event_sequence")
        self.rng.setstate(_restore_rng_state(snapshot.get("rng_state")))
        self.events = []
        stats = snapshot.get("player_stats")
        if not isinstance(stats, dict):
            raise ValueError("snapshot player stats are invalid")
        if set(stats) != set(self.player_stats):
            raise ValueError("snapshot player set does not match the inputs")
        self.player_stats = {
            player_id: _MutableBoxScore(**player_stats)
            for player_id, player_stats in stats.items()
        }
        lineups = snapshot.get("active_lineups")
        if not isinstance(lineups, dict) or set(lineups) != {
            self.inputs.home.id,
            self.inputs.away.id,
        }:
            raise ValueError("snapshot team lineups do not match the inputs")
        for team in (self.inputs.home, self.inputs.away):
            player_ids = lineups[team.id]
            roster_ids = {player.id for player in team.players}
            if (
                not isinstance(player_ids, list)
                or len(player_ids) != 5
                or len(set(player_ids)) != 5
                or not set(player_ids).issubset(roster_ids)
            ):
                raise ValueError(f"snapshot lineup is invalid for team {team.id}")
        self.active_lineups = {
            team_id: player_ids.copy()
            for team_id, player_ids in lineups.items()
        }
        fatigue = snapshot.get("player_fatigue")
        if not isinstance(fatigue, dict) or set(fatigue) != set(self.player_stats):
            raise ValueError("snapshot player fatigue set does not match the inputs")
        if any(
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            or not 0 <= value <= 100
            for value in fatigue.values()
        ):
            raise ValueError("snapshot player fatigue is out of range")
        self.player_fatigue = {
            player_id: float(value) for player_id, value in fatigue.items()
        }
        disqualified = snapshot.get("disqualified_players", [])
        if (
            not isinstance(disqualified, list)
            or not set(disqualified).issubset(self.player_stats)
        ):
            raise ValueError("snapshot disqualified player set does not match the inputs")
        self.disqualified_players = set(disqualified)
        if any(
            self.player_stats[player_id].personal_fouls < PERSONAL_FOUL_LIMIT
            for player_id in self.disqualified_players
        ):
            raise ValueError("snapshot contains an ineligible disqualified player")
        if any(
            self.disqualified_players.intersection(player_ids)
            for player_ids in self.active_lineups.values()
        ):
            raise ValueError("snapshot lineup contains a disqualified player")

    def simulate(self) -> MatchResult:
        self.begin()
        while not self.finished:
            self.advance(max_possessions=1)
        return self.result()

    def _simulate_possession(self, offense_id: str) -> str:
        defense_id = (
            self.inputs.away.id if offense_id == self.inputs.home.id else self.inputs.home.id
        )
        offense = self.inputs.home if offense_id == self.inputs.home.id else self.inputs.away
        defense = self.inputs.home if defense_id == self.inputs.home.id else self.inputs.away
        self.possession_index += 1
        possession_id = f"{self.inputs.match_id}-p{self.possession_index}"
        self._manage_rotations(offense)
        self._manage_rotations(defense)
        self.emit(
            EventType.POSSESSION_STARTED,
            team_id=offense_id,
            possession_id=possession_id,
        )
        shot_clock = self.inputs.shot_clock_seconds

        for _ in range(4):
            if self.clock <= 0:
                break
            offense_players = self._active_players(offense)
            defense_players = self._active_players(defense)
            handler = self._choose_player(offense_players)
            primary_defender = self._choose_player(defense_players)
            action = self.rng.choice(
                ("pick_and_roll", "drive", "isolation", "off_ball_action", "post_up")
            )
            self.emit(
                EventType.ACTION_CHOSEN,
                team_id=offense_id,
                player_id=handler.id,
                action=action,
                defender_id=primary_defender.id,
            )

            action_seconds = self.rng.randint(8, 18)
            elapsed = min(action_seconds, self.clock, shot_clock)
            self.clock -= elapsed
            shot_clock -= elapsed
            self._apply_fatigue(elapsed, offense, defense)
            if shot_clock <= 0 and self.clock > 0:
                self.player_stats[handler.id].turnovers += 1
                self.emit(
                    EventType.TURNOVER,
                    team_id=offense_id,
                    player_id=handler.id,
                    turnover_type="shot_clock",
                    possession_id=possession_id,
                )
                self.emit(
                    EventType.POSSESSION_ENDED,
                    team_id=offense_id,
                    possession_id=possession_id,
                    reason="shot_clock_violation",
                )
                return defense_id

            turnover_chance = _clamp(
                0.105
                + (50 - handler.ball_handling) * 0.0015
                + (primary_defender.defense - 50) * 0.0007
                + self.player_fatigue[handler.id] * 0.0005,
                0.035,
                0.22,
            )
            if self.rng.random() < turnover_chance:
                self.player_stats[handler.id].turnovers += 1
                self.emit(
                    EventType.TURNOVER,
                    team_id=offense_id,
                    player_id=handler.id,
                    turnover_type="live_ball",
                    possession_id=possession_id,
                )
                self.emit(
                    EventType.POSSESSION_ENDED,
                    team_id=offense_id,
                    possession_id=possession_id,
                    reason="turnover",
                )
                return defense_id

            shot_value = 3 if self.rng.randrange(100) < offense.three_point_tendency else 2
            if shot_value == 3:
                zone = "three_point"
                shooting_skill = handler.three_point_shooting
            else:
                zone = self.rng.choice(("at_rim", "midrange"))
                shooting_skill = (
                    handler.rim_shooting if zone == "at_rim" else handler.midrange_shooting
                )

            foul_chance = 0.055 + max(0, handler.rim_shooting - 50) * 0.0004
            if zone == "at_rim":
                foul_chance += 0.025
            if self.rng.random() < foul_chance:
                next_team_id = self._shooting_foul(
                    offense_id=offense_id,
                    defense_id=defense_id,
                    shooter=handler,
                    fouler=primary_defender,
                    shot_value=shot_value,
                    possession_id=possession_id,
                )
                if next_team_id is not None:
                    return next_team_id
                shot_clock = 14
                continue

            self.player_stats[handler.id].field_goals_attempted += 1
            if shot_value == 3:
                self.player_stats[handler.id].three_pointers_attempted += 1
            self.emit(
                EventType.SHOT_ATTEMPTED,
                team_id=offense_id,
                player_id=handler.id,
                shot_value=shot_value,
                zone=zone,
                action=action,
                possession_id=possession_id,
            )
            base_probability = {"at_rim": 0.59, "midrange": 0.41, "three_point": 0.355}[zone]
            make_probability = _clamp(
                base_probability
                + (shooting_skill - 50) * 0.0035
                - (primary_defender.defense - 50) * 0.0012
                - self.player_fatigue[handler.id] * 0.0008
                + self.player_fatigue[primary_defender.id] * 0.0003,
                0.08,
                0.88,
            )
            if self.rng.random() < make_probability:
                self.player_stats[handler.id].field_goals_made += 1
                if shot_value == 3:
                    self.player_stats[handler.id].three_pointers_made += 1
                self.add_points(offense_id, handler.id, shot_value)
                self.emit(
                    EventType.SHOT_MADE,
                    team_id=offense_id,
                    player_id=handler.id,
                    points=shot_value,
                    shot_value=shot_value,
                    zone=zone,
                    possession_id=possession_id,
                )
                assister = self._maybe_assist(offense, shooter_id=handler.id)
                if assister is not None:
                    self.player_stats[assister.id].assists += 1
                    self.emit(
                        EventType.ASSIST_RECORDED,
                        team_id=offense_id,
                        player_id=assister.id,
                        assisted_shooter_id=handler.id,
                        possession_id=possession_id,
                    )
                self.emit(
                    EventType.POSSESSION_ENDED,
                    team_id=offense_id,
                    possession_id=possession_id,
                    reason="made_field_goal",
                )
                return defense_id

            self.emit(
                EventType.SHOT_MISSED,
                team_id=offense_id,
                player_id=handler.id,
                shot_value=shot_value,
                zone=zone,
                possession_id=possession_id,
            )
            offensive_rebound = self._resolve_rebound(
                offense=offense,
                defense=defense,
                offense_id=offense_id,
                possession_id=possession_id,
                shot_value=shot_value,
            )
            if not offensive_rebound:
                self.emit(
                    EventType.POSSESSION_ENDED,
                    team_id=offense_id,
                    possession_id=possession_id,
                    reason="defensive_rebound",
                )
                return defense_id
            shot_clock = 14

        self.emit(
            EventType.POSSESSION_ENDED,
            team_id=offense_id,
            possession_id=possession_id,
            reason="possession_action_limit",
        )
        return defense_id

    def _shooting_foul(
        self,
        *,
        offense_id: str,
        defense_id: str,
        shooter: PlayerProfile,
        fouler: PlayerProfile,
        shot_value: int,
        possession_id: str,
    ) -> str | None:
        free_throw_count = shot_value
        fouler_stats = self.player_stats[fouler.id]
        fouler_stats.personal_fouls += 1
        self.emit(
            EventType.FOUL_CALLED,
            team_id=defense_id,
            player_id=fouler.id,
            foul_type="shooting",
            shooter_id=shooter.id,
            personal_fouls=fouler_stats.personal_fouls,
            possession_id=possession_id,
        )
        if fouler_stats.personal_fouls >= PERSONAL_FOUL_LIMIT:
            defense = (
                self.inputs.home if defense_id == self.inputs.home.id else self.inputs.away
            )
            self._disqualify_player(defense, fouler)
        self.emit(
            EventType.FREE_THROW_SEQUENCE_AWARDED,
            team_id=offense_id,
            player_id=shooter.id,
            attempts=free_throw_count,
            possession_id=possession_id,
        )
        for attempt in range(1, free_throw_count + 1):
            self.player_stats[shooter.id].free_throws_attempted += 1
            self.emit(
                EventType.FREE_THROW_ATTEMPTED,
                team_id=offense_id,
                player_id=shooter.id,
                attempt=attempt,
                attempts=free_throw_count,
                possession_id=possession_id,
            )
            if self.rng.random() < _clamp(shooter.free_throw_shooting / 100, 0.05, 0.98):
                self.player_stats[shooter.id].free_throws_made += 1
                self.add_points(offense_id, shooter.id, 1)
                self.emit(
                    EventType.FREE_THROW_MADE,
                    team_id=offense_id,
                    player_id=shooter.id,
                    points=1,
                    attempt=attempt,
                    possession_id=possession_id,
                )
            else:
                self.emit(
                    EventType.FREE_THROW_MISSED,
                    team_id=offense_id,
                    player_id=shooter.id,
                    attempt=attempt,
                    possession_id=possession_id,
                )
                if attempt == free_throw_count:
                    offense = (
                        self.inputs.home if offense_id == self.inputs.home.id else self.inputs.away
                    )
                    defense = (
                        self.inputs.home if defense_id == self.inputs.home.id else self.inputs.away
                    )
                    offensive_rebound = self._resolve_rebound(
                        offense=offense,
                        defense=defense,
                        offense_id=offense_id,
                        possession_id=possession_id,
                        shot_value=0,
                    )
                    return None if offensive_rebound else defense_id
        self.emit(
            EventType.POSSESSION_ENDED,
            team_id=offense_id,
            possession_id=possession_id,
            reason="shooting_foul_free_throws",
        )
        return defense_id

    def _resolve_rebound(
        self,
        *,
        offense: TeamProfile,
        defense: TeamProfile,
        offense_id: str,
        possession_id: str,
        shot_value: int,
    ) -> bool:
        offensive_rebounder = self._choose_player(self._active_players(offense))
        defensive_rebounder = self._choose_player(self._active_players(defense))
        offensive_rebound_chance = _clamp(
            0.24
            + (offensive_rebounder.offensive_rebounding - 50) * 0.001
            - (defensive_rebounder.defensive_rebounding - 50) * 0.0007,
            0.08,
            0.42,
        )
        is_offensive = self.rng.random() < offensive_rebound_chance
        rebounder = offensive_rebounder if is_offensive else defensive_rebounder
        rebound_team = offense.id if is_offensive else defense.id
        self.player_stats[rebounder.id].rebounds += 1
        self.emit(
            EventType.REBOUND,
            team_id=rebound_team,
            player_id=rebounder.id,
            rebound_type="offensive" if is_offensive else "defensive",
            missed_shot_value=shot_value,
            possession_id=possession_id,
        )
        return is_offensive

    def _choose_player(self, players: tuple[PlayerProfile, ...]) -> PlayerProfile:
        weights = [
            max(1, player.usage * (1 - self.player_fatigue[player.id] * 0.006))
            for player in players
        ]
        return self.rng.choices(players, weights=weights, k=1)[0]

    def _active_players(self, team: TeamProfile) -> tuple[PlayerProfile, ...]:
        players_by_id = {player.id: player for player in team.players}
        return tuple(
            players_by_id[player_id] for player_id in self.active_lineups[team.id]
        )

    def _manage_rotations(self, team: TeamProfile) -> None:
        lineup = self.active_lineups[team.id]
        bench = [
            player
            for player in team.players
            if player.id not in lineup
            and player.id not in self.disqualified_players
            and player.available
        ]
        if not bench:
            return
        outgoing_id = max(lineup, key=lambda player_id: self.player_fatigue[player_id])
        if self.player_fatigue[outgoing_id] < 60:
            return
        incoming = self._best_replacement(bench)
        outgoing = self.players_by_id[outgoing_id]
        lineup[lineup.index(outgoing_id)] = incoming.id
        self.emit(
            EventType.SUBSTITUTION,
            team_id=team.id,
            player_id=incoming.id,
            outgoing_player_id=outgoing.id,
            reason="fatigue",
            incoming_fatigue=self.player_fatigue[incoming.id],
            outgoing_fatigue=self.player_fatigue[outgoing.id],
        )

    def _disqualify_player(self, team: TeamProfile, player: PlayerProfile) -> None:
        lineup = self.active_lineups[team.id]
        lineup_index = lineup.index(player.id)
        bench = [
            candidate
            for candidate in team.players
            if candidate.id not in lineup
            and candidate.id not in self.disqualified_players
            and candidate.available
        ]
        if not bench:
            self.emit(
                EventType.FOUL_LIMIT_EXCEPTION,
                team_id=team.id,
                player_id=player.id,
                personal_fouls=self.player_stats[player.id].personal_fouls,
                reason="no_eligible_substitute",
            )
            return
        self.disqualified_players.add(player.id)
        lineup.pop(lineup_index)
        self.emit(
            EventType.PLAYER_FOULED_OUT,
            team_id=team.id,
            player_id=player.id,
            personal_fouls=self.player_stats[player.id].personal_fouls,
        )
        incoming = self._best_replacement(bench)
        lineup.insert(lineup_index, incoming.id)
        self.emit(
            EventType.SUBSTITUTION,
            team_id=team.id,
            player_id=incoming.id,
            outgoing_player_id=player.id,
            reason="foul_disqualification",
            incoming_fatigue=self.player_fatigue[incoming.id],
            outgoing_fatigue=self.player_fatigue[player.id],
        )

    def _best_replacement(self, players: list[PlayerProfile]) -> PlayerProfile:
        return max(
            players,
            key=lambda player: (
                player.stamina - self.player_fatigue[player.id]
                + player.decision_making * 0.1
            ),
        )

    def _apply_fatigue(
        self,
        elapsed: int,
        offense: TeamProfile,
        defense: TeamProfile,
    ) -> None:
        game_length = self.inputs.regulation_period_seconds * 4
        active_ids = set(self.active_lineups[offense.id] + self.active_lineups[defense.id])
        for player_id, stats in self.player_stats.items():
            if player_id in active_ids:
                stats.minutes_seconds += elapsed
                stamina = self.players_by_id[player_id].stamina
                increase = elapsed * (1.5 - stamina / 100) * 100 / game_length
                self.player_fatigue[player_id] = min(
                    100, self.player_fatigue[player_id] + increase
                )
            else:
                recovery = elapsed * 100 / game_length
                self.player_fatigue[player_id] = max(
                    0, self.player_fatigue[player_id] - recovery
                )

    def _maybe_assist(
        self,
        team: TeamProfile,
        *,
        shooter_id: str,
    ) -> PlayerProfile | None:
        eligible = tuple(
            player for player in self._active_players(team) if player.id != shooter_id
        )
        if not eligible or self.rng.random() >= 0.62:
            return None
        return self._choose_player(eligible)

    def _box_scores(self) -> tuple[PlayerBoxScore, ...]:
        lines: list[PlayerBoxScore] = []
        for player_id in sorted(self.player_stats):
            mutable = self.player_stats[player_id]
            lines.append(
                PlayerBoxScore(
                    player_id=player_id,
                    team_id=self.team_for_player[player_id],
                    points=mutable.points,
                    field_goals_made=mutable.field_goals_made,
                    field_goals_attempted=mutable.field_goals_attempted,
                    three_pointers_made=mutable.three_pointers_made,
                    three_pointers_attempted=mutable.three_pointers_attempted,
                    free_throws_made=mutable.free_throws_made,
                    free_throws_attempted=mutable.free_throws_attempted,
                    rebounds=mutable.rebounds,
                    assists=mutable.assists,
                    turnovers=mutable.turnovers,
                    minutes_seconds=mutable.minutes_seconds,
                    personal_fouls=mutable.personal_fouls,
                )
            )
        return tuple(lines)


def simulate_game(inputs: MatchInputs) -> MatchResult:
    """Run a deterministic single-game simulation from immutable match inputs."""
    return _MatchRunner(inputs).simulate()


class MatchSession:
    """Incremental, checkpointable match execution."""

    def __init__(self, inputs: MatchInputs, snapshot: dict[str, object] | None = None) -> None:
        self._runner = _MatchRunner(inputs)
        self._restored = snapshot is not None
        if snapshot is not None:
            self._runner.restore(snapshot)

    def advance(self, max_possessions: int = 1) -> MatchProgress:
        return self._runner.advance(max_possessions)

    def snapshot(self) -> dict[str, object]:
        return self._runner.snapshot()

    def result(self, events: tuple[MatchEvent, ...] | None = None) -> MatchResult:
        if self._restored and events is None:
            raise RuntimeError("restored sessions require complete events from the event store")
        return self._runner.result(events)


def _nested_lists(value: object) -> object:
    if isinstance(value, tuple):
        return [_nested_lists(item) for item in value]
    return value


def _snapshot_int(snapshot: dict[str, object], key: str) -> int:
    value = snapshot.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"snapshot {key} is invalid")
    return value


def _restore_rng_state(value: object) -> tuple[int, tuple[int, ...], float | None]:
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("snapshot random-generator state is invalid")
    version, internal_state, gaussian_value = value
    if (
        not isinstance(version, int)
        or isinstance(version, bool)
        or not isinstance(internal_state, list)
        or any(not isinstance(item, int) or isinstance(item, bool) for item in internal_state)
        or (
            gaussian_value is not None
            and (
                not isinstance(gaussian_value, (int, float))
                or isinstance(gaussian_value, bool)
                or not math.isfinite(gaussian_value)
            )
        )
    ):
        raise ValueError("snapshot random-generator state is invalid")
    return (
        version,
        tuple(internal_state),
        None if gaussian_value is None else float(gaussian_value),
    )


def _clamp(value: float, lower: float, upper: float) -> float:
    return min(upper, max(lower, value))
