"""Deterministic, fixed-step spatial match model."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass

from basketball_sim.domain.match import (
    PERSONAL_FOUL_LIMIT,
    EventType,
    MatchEvent,
    MatchInputs,
    MatchProgress,
    MatchResult,
    MatchSession,
    PlayerProfile,
    TeamProfile,
    _MatchRunner,
)

ENGINE_VERSION = "match-spatial-0.3.0"
LEGACY_ENGINE_VERSION = "match-spatial-0.1.0"
PREVIOUS_ENGINE_VERSION = "match-spatial-0.2.0"
COURT_LENGTH_FEET = 94.0
COURT_WIDTH_FEET = 50.0
TICK_SECONDS = 0.1
TICKS_PER_SECOND = 10
PLAYER_RADIUS_FEET = 1.25
MAX_PLAYER_SPEED_FEET_PER_SECOND = 11.0
DEFAULT_SHOT_BASELINES = {
    "at_rim": 0.60,
    "midrange": 0.41,
    "three_point": 0.35,
}


@dataclass(frozen=True, slots=True)
class SpatialTuning:
    shot_probability_offset: float = 0.0
    three_point_tendency_multiplier: float = 1.0

    def __post_init__(self) -> None:
        if (
            not math.isfinite(self.shot_probability_offset)
            or not -0.25 <= self.shot_probability_offset <= 0.25
        ):
            raise ValueError(
                "shot_probability_offset must be finite and between -0.25 and 0.25"
            )
        if (
            not math.isfinite(self.three_point_tendency_multiplier)
            or not 0.25 <= self.three_point_tendency_multiplier <= 2.0
        ):
            raise ValueError(
                "three_point_tendency_multiplier must be finite and between 0.25 and 2.0"
            )


@dataclass(slots=True)
class _Body:
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0


class _SpatialMatchRunner(_MatchRunner):
    engine_version = ENGINE_VERSION
    snapshot_schema_version = 5

    def __init__(self, inputs: MatchInputs, tuning: SpatialTuning) -> None:
        super().__init__(inputs)
        self.tuning = tuning
        self.bodies = {
            player_id: _Body(
                x=47.0 + (index % 2) * 2.0,
                y=15.0 + (index % 5) * 5.0,
            )
            for index, player_id in enumerate(self.players_by_id)
        }
        self.ball_x = 47.0
        self.ball_y = 25.0
        self.ball_owner: str | None = None
        self.clock_tick_remainder = 0
        self.shot_clock_ticks = inputs.shot_clock_seconds * TICKS_PER_SECOND

    def snapshot(self) -> dict[str, object]:
        state = super().snapshot()
        state.pop("checksum")
        state["court_state"] = {
            "players": {
                player_id: [body.x, body.y, body.vx, body.vy]
                for player_id, body in sorted(self.bodies.items())
            },
            "ball": [self.ball_x, self.ball_y],
            "ball_owner": self.ball_owner,
            "clock_tick_remainder": self.clock_tick_remainder,
            "shot_clock_ticks": self.shot_clock_ticks,
            "tuning": asdict(self.tuning),
        }
        state["checksum"] = _checksum(state)
        return state

    def restore(self, snapshot: dict[str, object]) -> None:
        snapshot_version = snapshot.get("snapshot_schema_version")
        is_legacy_snapshot = (
            snapshot.get("engine_version") == LEGACY_ENGINE_VERSION
            and snapshot_version in (3, 4)
        )
        is_previous_snapshot = (
            snapshot.get("engine_version") == PREVIOUS_ENGINE_VERSION
            and snapshot_version == self.snapshot_schema_version
        )
        if is_legacy_snapshot or is_previous_snapshot:
            state = {key: value for key, value in snapshot.items() if key != "checksum"}
            if snapshot.get("checksum") != _checksum(state):
                raise ValueError("snapshot checksum is invalid")
            migrated = dict(state)
            migrated["snapshot_schema_version"] = self.snapshot_schema_version
            migrated["engine_version"] = self.engine_version
            court_state = migrated.get("court_state")
            if not isinstance(court_state, dict):
                raise ValueError("snapshot court state is invalid")
            court_state = dict(court_state)
            court_state.setdefault("tuning", asdict(SpatialTuning()))
            migrated["court_state"] = court_state
            migrated["checksum"] = _checksum(migrated)
            snapshot = migrated
        super().restore(snapshot)
        court = snapshot.get("court_state")
        if not isinstance(court, dict):
            raise ValueError("snapshot court state is invalid")
        snapshot_tuning = court.get("tuning")
        if snapshot_tuning is not None and snapshot_tuning != asdict(self.tuning):
            raise ValueError("snapshot spatial tuning does not match the session")
        players = court.get("players")
        if not isinstance(players, dict) or set(players) != set(self.players_by_id):
            raise ValueError("snapshot court player set does not match the inputs")
        restored: dict[str, _Body] = {}
        for player_id, coordinates in players.items():
            if (
                not isinstance(coordinates, list)
                or len(coordinates) != 4
                or any(
                    not isinstance(value, (int, float))
                    or isinstance(value, bool)
                    or not math.isfinite(value)
                    for value in coordinates
                )
            ):
                raise ValueError(f"snapshot court position is invalid for {player_id}")
            x, y, vx, vy = (float(value) for value in coordinates)
            if not 0 <= x <= COURT_LENGTH_FEET or not 0 <= y <= COURT_WIDTH_FEET:
                raise ValueError(f"snapshot court position is out of bounds for {player_id}")
            if math.hypot(vx, vy) > MAX_PLAYER_SPEED_FEET_PER_SECOND + 0.01:
                raise ValueError(f"snapshot court velocity is invalid for {player_id}")
            restored[player_id] = _Body(x, y, vx, vy)
        ball = court.get("ball")
        owner = court.get("ball_owner")
        remainder = court.get("clock_tick_remainder")
        shot_clock = court.get("shot_clock_ticks")
        if (
            not isinstance(ball, list)
            or len(ball) != 2
            or any(
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not math.isfinite(value)
                for value in ball
            )
            or not 0 <= float(ball[0]) <= COURT_LENGTH_FEET
            or not 0 <= float(ball[1]) <= COURT_WIDTH_FEET
        ):
            raise ValueError("snapshot ball position is invalid")
        if owner is not None and (not isinstance(owner, str) or owner not in self.players_by_id):
            raise ValueError("snapshot ball owner is invalid")
        if (
            not isinstance(remainder, int)
            or isinstance(remainder, bool)
            or not 0 <= remainder < TICKS_PER_SECOND
            or not isinstance(shot_clock, int)
            or isinstance(shot_clock, bool)
            or shot_clock < 0
        ):
            raise ValueError("snapshot spatial clock state is invalid")
        self.bodies = restored
        self.ball_x, self.ball_y = float(ball[0]), float(ball[1])
        self.ball_owner = owner
        self.clock_tick_remainder = remainder
        self.shot_clock_ticks = shot_clock

    def _attack_direction(self, team_id: str) -> int:
        home_direction = 1 if self.period % 2 == 1 else -1
        return home_direction if team_id == self.inputs.home.id else -home_direction

    def _basket_x(self, direction: int) -> float:
        return 88.0 if direction > 0 else 6.0

    def _anchors(self, team: TeamProfile, direction: int) -> dict[str, tuple[float, float]]:
        rim_x = self._basket_x(direction)
        points = (
            (rim_x - direction * 25.0, 25.0),
            (rim_x - direction * 16.0, 25.0),
            (rim_x - direction * 24.0, 10.0),
            (rim_x - direction * 24.0, 40.0),
            (rim_x - direction * 21.0, 5.0),
        )
        return {
            player.id: points[index % len(points)]
            for index, player in enumerate(self._active_players(team))
        }

    def _defense_targets(
        self,
        offense: TeamProfile,
        defense: TeamProfile,
        offense_targets: dict[str, tuple[float, float]],
        direction: int,
    ) -> dict[str, tuple[float, float]]:
        attackers = self._active_players(offense)
        defenders = self._active_players(defense)
        return {
            defender.id: (
                offense_targets[attackers[index % len(attackers)].id][0]
                + direction * 3.0,
                offense_targets[attackers[index % len(attackers)].id][1],
            )
            for index, defender in enumerate(defenders)
        }

    def _simulate_possession(self, offense_id: str) -> str:
        clock_before = self.clock
        defense_id = (
            self.inputs.away.id if offense_id == self.inputs.home.id else self.inputs.home.id
        )
        offense = self.inputs.home if offense_id == self.inputs.home.id else self.inputs.away
        defense = self.inputs.home if defense_id == self.inputs.home.id else self.inputs.away
        self.possession_index += 1
        possession_id = f"{self.inputs.match_id}-p{self.possession_index}"
        self._manage_rotations(offense)
        self._manage_rotations(defense)
        self.shot_clock_ticks = self.inputs.shot_clock_seconds * TICKS_PER_SECOND
        self.emit(
            EventType.POSSESSION_STARTED,
            team_id=offense_id,
            possession_id=possession_id,
        )
        direction = self._attack_direction(offense_id)
        offense_anchors = self._anchors(offense, direction)
        defense_anchors = self._defense_targets(
            offense, defense, offense_anchors, direction
        )
        handler = self._choose_player(self._active_players(offense))
        self.ball_owner = handler.id
        self._run_phase(
            offense,
            defense,
            offense_anchors,
            defense_anchors,
            handler=handler,
            ticks=30,
        )
        screen_candidates = [
            player for player in self._active_players(offense) if player.id != handler.id
        ]
        screener = max(
            screen_candidates,
            key=lambda player: player.offensive_rebounding + player.stamina,
        )
        primary_defender = min(
            self._active_players(defense),
            key=lambda player: _distance(self.bodies[player.id], self.bodies[handler.id]),
        )
        screen_body = self.bodies[handler.id]
        defender_body = self.bodies[primary_defender.id]
        screen_target = (
            (screen_body.x + defender_body.x) / 2,
            (screen_body.y + defender_body.y) / 2,
        )
        screen_targets = dict(offense_anchors)
        screen_targets[screener.id] = screen_target
        self.emit(
            EventType.ACTION_CHOSEN,
            team_id=offense_id,
            player_id=handler.id,
            action="pick_and_roll",
            defender_id=primary_defender.id,
        )
        self._run_phase(
            offense,
            defense,
            screen_targets,
            defense_anchors,
            handler=handler,
            screener=screener,
            primary_defender=primary_defender,
            screen_active=True,
            ticks=25,
        )
        screen_effective = (
            _distance(self.bodies[screener.id], self.bodies[primary_defender.id]) < 3.5
            and _distance(self.bodies[screener.id], self.bodies[handler.id]) < 5.0
        )
        if screen_effective:
            self.emit(
                EventType.SCREEN_SET,
                team_id=offense_id,
                player_id=screener.id,
                handler_id=handler.id,
                defender_id=primary_defender.id,
                x=self.bodies[screener.id].x,
                y=self.bodies[screener.id].y,
                screen_type="on_ball",
            )

        rim_x = self._basket_x(direction)
        read_targets = dict(screen_targets)
        read_targets[screener.id] = (
            self.bodies[screener.id].x,
            self.bodies[screener.id].y,
        )
        self._run_phase(
            offense,
            defense,
            read_targets,
            defense_anchors,
            handler=handler,
            screener=screener,
            primary_defender=primary_defender,
            screen_active=screen_effective,
            ticks=25,
        )
        handler_distance = math.hypot(
            rim_x - self.bodies[handler.id].x,
            25.0 - self.bodies[handler.id].y,
        )
        defender_gap = _distance(
            self.bodies[handler.id], self.bodies[primary_defender.id]
        )
        take_perimeter_shot = (
            handler_distance >= 23.75
            and defender_gap >= 3.5
            and self.rng.random()
            < min(100, offense.three_point_tendency * self.tuning.three_point_tendency_multiplier)
            / 100
            * (0.5 + handler.three_point_shooting / 200)
        )
        drive_y = min(43.0, max(7.0, self.bodies[handler.id].y))
        contact = False
        if take_perimeter_shot:
            self.emit(
                EventType.ACTION_CHOSEN,
                team_id=offense_id,
                player_id=handler.id,
                action="pick_and_roll_pull_up",
                defender_id=primary_defender.id,
            )
        else:
            self.emit(
                EventType.DRIVE_STARTED,
                team_id=offense_id,
                player_id=handler.id,
                start_x=self.bodies[handler.id].x,
                start_y=self.bodies[handler.id].y,
                target_x=rim_x - direction * 2.0,
                target_y=drive_y,
                screen_used=screen_effective,
            )
            drive_targets = dict(offense_anchors)
            drive_targets[handler.id] = (rim_x - direction * 2.0, drive_y)
            contact = self._run_phase(
                offense,
                defense,
                drive_targets,
                defense_anchors,
                handler=handler,
                screener=screener,
                primary_defender=primary_defender,
                screen_active=screen_effective,
                driving=True,
                ticks=40,
            )
        if contact:
            self.emit(
                EventType.PLAYER_CONTACT,
                team_id=defense_id,
                player_id=primary_defender.id,
                opponent_id=handler.id,
                x=self.bodies[handler.id].x,
                y=self.bodies[handler.id].y,
                contact_type="drive",
            )
            foul_chance = _clamp_probability(
                0.20 + max(0, handler.rim_shooting - 50) * 0.0015
            )
            if self.rng.random() < foul_chance:
                if self.rng.random() < 0.55:
                    shot_value = self._shot_value(handler, direction)
                    next_team = self._shooting_foul(
                        offense_id=offense_id,
                        defense_id=defense_id,
                        shooter=handler,
                        fouler=primary_defender,
                        shot_value=shot_value,
                        possession_id=possession_id,
                    )
                    if next_team is not None:
                        return self._finish_possession(
                            clock_before, offense, defense, next_team
                        )
                else:
                    self._non_shooting_foul(
                        defense, primary_defender, handler, possession_id
                    )

        if not take_perimeter_shot:
            defender_gap = _distance(
                self.bodies[handler.id], self.bodies[primary_defender.id]
            )
            help_defenders = sum(
                _distance(self.bodies[handler.id], self.bodies[player.id]) < 5.0
                for player in self._active_players(defense)
                if player.id != primary_defender.id
            )
            turnover_probability = _clamp_probability(
                0.015
                + max(0.0, 5.0 - defender_gap) * 0.009
                + max(0, primary_defender.steal - handler.ball_handling) * 0.0006
                + min(2, help_defenders) * 0.018
                + self.player_fatigue[handler.id] * 0.00035
            )
            if self.rng.random() < turnover_probability:
                self.player_stats[handler.id].turnovers += 1
                self.ball_owner = primary_defender.id
                self.emit(
                    EventType.TURNOVER,
                    team_id=offense_id,
                    player_id=handler.id,
                    turnover_type="lost_ball",
                    forced_by=primary_defender.id,
                    help_defenders=help_defenders,
                    possession_id=possession_id,
                )
                self.emit(
                    EventType.POSSESSION_ENDED,
                    team_id=offense_id,
                    possession_id=possession_id,
                    reason="lost_ball",
                )
                return self._finish_possession(
                    clock_before, offense, defense, defense_id
                )

        passer_id: str | None = None
        passed_player_ids = {handler.id}
        for pass_index in range(2):
            pass_defender = self._nearest_defender(handler, defense)
            defender_distance = _distance(
                self.bodies[handler.id], self.bodies[pass_defender.id]
            )
            receiver = self._best_receiver(
                offense, handler, defense, excluded_ids=passed_player_ids
            )
            pass_probability = max(
                0.12,
                min(
                    0.80,
                    (0.55 if pass_index == 0 else 0.40)
                    + max(0.0, 4.0 - defender_distance) * 0.06
                    + (handler.passing - 50) * 0.002
                    + (handler.decision_making - 50) * 0.001,
                ),
            )
            if receiver is None or self.rng.random() >= pass_probability:
                break
            pass_result = self._pass(
                offense,
                defense,
                handler,
                receiver,
                offense_anchors,
                defense_anchors,
                possession_id,
            )
            if pass_result is None:
                return self._finish_possession(clock_before, offense, defense, defense_id)
            passer_id = handler.id
            passed_player_ids.add(handler.id)
            handler = receiver
            passed_player_ids.add(handler.id)
            receiver_distance = math.hypot(
                self._basket_x(direction) - self.bodies[handler.id].x,
                25.0 - self.bodies[handler.id].y,
            )
            receiver_defender = self._nearest_defender(handler, defense)
            if receiver_distance < 23.75 or _distance(
                self.bodies[handler.id], self.bodies[receiver_defender.id]
            ) < 3.5:
                follow_through = dict(offense_anchors)
                follow_through[handler.id] = (
                    self._basket_x(direction) - direction * 7.0,
                    min(43.0, max(7.0, self.bodies[handler.id].y)),
                )
                self._run_phase(
                    offense,
                    defense,
                    follow_through,
                    defense_anchors,
                    handler=handler,
                    primary_defender=receiver_defender,
                    ticks=20,
                )

        for _ in range(2):
            if self.clock <= 0 or self.shot_clock_ticks <= 0:
                break
            shot_value = self._shot_value(handler, direction)
            zone = self._shot_zone(handler, direction)
            defender = self._nearest_defender(handler, defense)
            contest_distance = _distance(self.bodies[handler.id], self.bodies[defender.id])
            self.player_stats[handler.id].field_goals_attempted += 1
            if shot_value == 3:
                self.player_stats[handler.id].three_pointers_attempted += 1
            self.emit(
                EventType.SHOT_ATTEMPTED,
                team_id=offense_id,
                player_id=handler.id,
                shot_value=shot_value,
                zone=zone,
                x=self.bodies[handler.id].x,
                y=self.bodies[handler.id].y,
                defender_id=defender.id,
                contest_distance_feet=contest_distance,
                possession_id=possession_id,
            )
            if contest_distance < 6.0:
                self.emit(
                    EventType.SHOT_CONTESTED,
                    team_id=defense_id,
                    player_id=defender.id,
                    shooter_id=handler.id,
                    distance_feet=contest_distance,
                    contest_level="heavy" if contest_distance < 2.0 else "light",
                    possession_id=possession_id,
                )
            make_probability = self._make_probability(
                handler, defender, zone, contest_distance
            )
            made = self.rng.random() < make_probability
            landing = self._animate_shot(handler, direction, made)
            if made:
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
                    x=self.bodies[handler.id].x,
                    y=self.bodies[handler.id].y,
                    possession_id=possession_id,
                )
                if passer_id is not None:
                    self.player_stats[passer_id].assists += 1
                    self.emit(
                        EventType.ASSIST_RECORDED,
                        team_id=offense_id,
                        player_id=passer_id,
                        assisted_shooter_id=handler.id,
                        possession_id=possession_id,
                    )
                self.emit(
                    EventType.POSSESSION_ENDED,
                    team_id=offense_id,
                    possession_id=possession_id,
                    reason="made_field_goal",
                )
                self.ball_owner = None
                return self._finish_possession(clock_before, offense, defense, defense_id)

            self.emit(
                EventType.SHOT_MISSED,
                team_id=offense_id,
                player_id=handler.id,
                shot_value=shot_value,
                zone=zone,
                x=self.bodies[handler.id].x,
                y=self.bodies[handler.id].y,
                possession_id=possession_id,
            )
            offensive_rebound, rebounder = self._spatial_rebound(
                offense, defense, possession_id, shot_value, landing
            )
            if not offensive_rebound:
                self.emit(
                    EventType.POSSESSION_ENDED,
                    team_id=offense_id,
                    possession_id=possession_id,
                    reason="defensive_rebound",
                )
                return self._finish_possession(clock_before, offense, defense, defense_id)
            handler = rebounder
            passer_id = None
            self.shot_clock_ticks = 14 * TICKS_PER_SECOND
            self._run_phase(
                offense,
                defense,
                offense_anchors,
                defense_anchors,
                handler=handler,
                ticks=6,
            )
        if self.shot_clock_ticks <= 0 and self.clock > 0:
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
            reason=(
                "shot_clock_violation"
                if self.shot_clock_ticks <= 0 and self.clock > 0
                else "period_expired"
            ),
        )
        self.ball_owner = None
        return self._finish_possession(clock_before, offense, defense, defense_id)

    def _finish_possession(
        self,
        clock_before: int,
        offense: TeamProfile,
        defense: TeamProfile,
        next_team_id: str,
    ) -> str:
        elapsed = max(0, clock_before - self.clock)
        if elapsed:
            self._apply_fatigue(elapsed, offense, defense)
        return next_team_id

    def _run_phase(
        self,
        offense: TeamProfile,
        defense: TeamProfile,
        offense_targets: dict[str, tuple[float, float]],
        defense_targets: dict[str, tuple[float, float]],
        *,
        handler: PlayerProfile,
        screener: PlayerProfile | None = None,
        primary_defender: PlayerProfile | None = None,
        screen_active: bool = False,
        driving: bool = False,
        ticks: int,
    ) -> bool:
        offense_players = self._active_players(offense)
        defense_players = self._active_players(defense)
        contact = False
        for _ in range(ticks):
            if self.clock <= 0 or self.shot_clock_ticks <= 0:
                break
            targets = dict(offense_targets)
            targets.update(defense_targets)
            if driving and primary_defender is not None:
                direction = self._attack_direction(offense.id)
                handler_body = self.bodies[handler.id]
                targets[primary_defender.id] = (
                    handler_body.x + direction * 2.0,
                    handler_body.y,
                )
                nearest = self._nearest_defender(handler, defense)
                if _distance(handler_body, self.bodies[nearest.id]) < 14:
                    for defender in defense_players:
                        if defender.id != primary_defender.id:
                            body = self.bodies[defender.id]
                            targets[defender.id] = (
                                (body.x + handler_body.x) / 2,
                                (body.y + handler_body.y) / 2,
                            )
            blocked_defender = None
            if screen_active and screener is not None and primary_defender is not None:
                if _distance(
                    self.bodies[screener.id], self.bodies[primary_defender.id]
                ) < 3.2:
                    blocked_defender = primary_defender.id
            for player in offense_players + defense_players:
                body = self.bodies[player.id]
                target = targets.get(player.id, (body.x, body.y))
                speed_factor = max(0.55, 1.0 - self.player_fatigue[player.id] / 180)
                physical_speed = 8.5 + (player.speed / 100) * 3.5
                acceleration_factor = 0.9 + (player.acceleration / 100) * 0.2
                speed = min(
                    MAX_PLAYER_SPEED_FEET_PER_SECOND,
                    physical_speed * speed_factor * acceleration_factor,
                )
                if player.id == blocked_defender:
                    speed *= 0.35
                _move_body(body, target, speed)
            if handler.id in self.bodies:
                self.ball_owner = handler.id
                self.ball_x = self.bodies[handler.id].x
                self.ball_y = self.bodies[handler.id].y
            contacts = self._resolve_player_collisions(offense_players, defense_players)
            if primary_defender is not None and (handler.id, primary_defender.id) in contacts:
                contact = True
            self.clock_tick_remainder += 1
            self.shot_clock_ticks -= 1
            if self.clock_tick_remainder >= TICKS_PER_SECOND:
                self.clock -= 1
                self.clock_tick_remainder -= TICKS_PER_SECOND
        return contact

    def _resolve_player_collisions(
        self,
        offense: tuple[PlayerProfile, ...],
        defense: tuple[PlayerProfile, ...],
    ) -> set[tuple[str, str]]:
        contacts: set[tuple[str, str]] = set()
        players = offense + defense
        for offense_player in offense:
            for defense_player in defense:
                left = self.bodies[offense_player.id]
                right = self.bodies[defense_player.id]
                dx = right.x - left.x
                dy = right.y - left.y
                distance = math.hypot(dx, dy)
                minimum = PLAYER_RADIUS_FEET * 2
                if distance >= minimum:
                    continue
                contacts.add((offense_player.id, defense_player.id))
                if distance == 0:
                    dx, dy, distance = 1.0, 0.0, 1.0
                overlap = minimum - distance
                nx, ny = dx / distance, dy / distance
                left.x -= nx * overlap / 2
                left.y -= ny * overlap / 2
                right.x += nx * overlap / 2
                right.y += ny * overlap / 2
        for player in players:
            body = self.bodies[player.id]
            body.x = min(COURT_LENGTH_FEET - 2, max(2, body.x))
            body.y = min(COURT_WIDTH_FEET - 2, max(2, body.y))
        return contacts

    def _best_receiver(
        self,
        offense: TeamProfile,
        handler: PlayerProfile,
        defense: TeamProfile,
        *,
        excluded_ids: set[str] | None = None,
    ) -> PlayerProfile | None:
        candidates = [
            player for player in self._active_players(offense)
            if player.id != handler.id
            and (excluded_ids is None or player.id not in excluded_ids)
        ]
        defenders = self._active_players(defense)
        if not candidates:
            return None
        return max(
            candidates,
            key=lambda player: min(
                _distance(self.bodies[player.id], self.bodies[defender.id])
                for defender in defenders
            )
            + player.passing * 0.01,
        )

    def _non_shooting_foul(
        self,
        defense: TeamProfile,
        fouler: PlayerProfile,
        offensive_player: PlayerProfile,
        possession_id: str,
    ) -> None:
        stats = self.player_stats[fouler.id]
        stats.personal_fouls += 1
        self.emit(
            EventType.FOUL_CALLED,
            team_id=defense.id,
            player_id=fouler.id,
            foul_type="non_shooting",
            offensive_player_id=offensive_player.id,
            personal_fouls=stats.personal_fouls,
            possession_id=possession_id,
        )
        if stats.personal_fouls >= PERSONAL_FOUL_LIMIT:
            self._disqualify_player(defense, fouler)

    def _nearest_defender(
        self, player: PlayerProfile, defense: TeamProfile
    ) -> PlayerProfile:
        return min(
            self._active_players(defense),
            key=lambda defender: _distance(
                self.bodies[player.id], self.bodies[defender.id]
            ),
        )

    def _pass(
        self,
        offense: TeamProfile,
        defense: TeamProfile,
        passer: PlayerProfile,
        receiver: PlayerProfile,
        offense_targets: dict[str, tuple[float, float]],
        defense_targets: dict[str, tuple[float, float]],
        possession_id: str,
    ) -> PlayerProfile | None:
        start = self.bodies[passer.id]
        end = self.bodies[receiver.id]
        start_x, start_y, end_x, end_y = start.x, start.y, end.x, end.y
        distance = math.hypot(end_x - start_x, end_y - start_y)
        flight_ticks = max(4, min(12, math.ceil(distance / 2.5)))
        self.emit(
            EventType.PASS_ATTEMPTED,
            team_id=offense.id,
            player_id=passer.id,
            receiver_id=receiver.id,
            start_x=start_x,
            start_y=start_y,
            target_x=end_x,
            target_y=end_y,
            possession_id=possession_id,
        )
        intercepting_defender: PlayerProfile | None = None
        closest_path_distance = float("inf")
        for defender in self._active_players(defense):
            path_distance = _point_to_segment_distance(
                self.bodies[defender.id], start_x, start_y, end_x, end_y
            )
            if path_distance < closest_path_distance:
                closest_path_distance = path_distance
                intercepting_defender = defender
        intercept_probability = max(
            0.0,
            min(0.65, (2.6 - closest_path_distance) * 0.14
                + (intercepting_defender.defense - passer.passing) * 0.0015),
        ) if intercepting_defender is not None else 0.0
        for tick in range(1, flight_ticks + 1):
            self._run_phase(
                offense,
                defense,
                offense_targets,
                defense_targets,
                handler=passer,
                ticks=1,
            )
            fraction = tick / flight_ticks
            self.ball_x = start_x + (end_x - start_x) * fraction
            self.ball_y = start_y + (end_y - start_y) * fraction
        if self.rng.random() < intercept_probability:
            assert intercepting_defender is not None
            self.ball_owner = intercepting_defender.id
            self.player_stats[passer.id].turnovers += 1
            self.emit(
                EventType.PASS_INTERCEPTED,
                team_id=defense.id,
                player_id=intercepting_defender.id,
                passer_id=passer.id,
                receiver_id=receiver.id,
                distance_feet=closest_path_distance,
                possession_id=possession_id,
            )
            self.emit(
                EventType.TURNOVER,
                team_id=offense.id,
                player_id=passer.id,
                turnover_type="intercepted_pass",
                possession_id=possession_id,
            )
            self.emit(
                EventType.POSSESSION_ENDED,
                team_id=offense.id,
                possession_id=possession_id,
                reason="intercepted_pass",
            )
            return None
        self.ball_owner = receiver.id
        self.ball_x, self.ball_y = end_x, end_y
        self.emit(
            EventType.PASS_COMPLETED,
            team_id=offense.id,
            player_id=passer.id,
            receiver_id=receiver.id,
            distance_feet=distance,
            possession_id=possession_id,
        )
        return receiver

    def _shot_value(self, shooter: PlayerProfile, direction: int) -> int:
        rim = self._basket_x(direction)
        distance = math.hypot(
            rim - self.bodies[shooter.id].x,
            25.0 - self.bodies[shooter.id].y,
        )
        return 3 if distance >= 23.75 else 2

    def _shot_zone(self, shooter: PlayerProfile, direction: int) -> str:
        distance = math.hypot(
            self._basket_x(direction) - self.bodies[shooter.id].x,
            25.0 - self.bodies[shooter.id].y,
        )
        if distance <= 8.0:
            return "at_rim"
        if self._shot_value(shooter, direction) == 3:
            return "three_point"
        return "midrange"

    def _make_probability(
        self,
        shooter: PlayerProfile,
        defender: PlayerProfile,
        zone: str,
        contest_distance: float,
    ) -> float:
        skill = {
            "at_rim": shooter.rim_shooting,
            "midrange": shooter.midrange_shooting,
            "three_point": shooter.three_point_shooting,
        }[zone]
        baseline = DEFAULT_SHOT_BASELINES[zone]
        contest = max(0.0, 6.0 - contest_distance) * 0.018
        defensive_skill = {
            "at_rim": defender.interior_defense,
            "midrange": defender.defense,
            "three_point": defender.perimeter_defense,
        }[zone]
        return max(
            0.05,
            min(
                0.90,
                baseline
                + self.tuning.shot_probability_offset
                + (skill - 50) * 0.0035
                - contest
                - (defensive_skill - 50) * 0.0007
                + (shooter.offensive_awareness - 50) * 0.0003
                - self.player_fatigue[shooter.id] * 0.0007,
            ),
        )

    def _animate_shot(
        self, shooter: PlayerProfile, direction: int, made: bool
    ) -> tuple[float, float]:
        rim_x = self._basket_x(direction)
        rim_y = 25.0
        start_x, start_y = self.bodies[shooter.id].x, self.bodies[shooter.id].y
        miss_offset = 0.0 if made else self.rng.uniform(-7.0, 7.0)
        landing_x = min(90.0, max(4.0, rim_x + miss_offset * 0.6))
        landing_y = min(47.0, max(3.0, rim_y + self.rng.uniform(-6.0, 6.0)))
        self.ball_owner = None
        for tick in range(1, 9):
            fraction = tick / 8
            self.ball_x = start_x + (rim_x - start_x) * fraction
            self.ball_y = start_y + (rim_y - start_y) * fraction
            if self.clock > 0 and self.shot_clock_ticks > 0:
                self.clock_tick_remainder += 1
                self.shot_clock_ticks -= 1
                if self.clock_tick_remainder >= TICKS_PER_SECOND:
                    self.clock -= 1
                    self.clock_tick_remainder -= TICKS_PER_SECOND
        self.ball_x, self.ball_y = landing_x, landing_y
        return landing_x, landing_y

    def _spatial_rebound(
        self,
        offense: TeamProfile,
        defense: TeamProfile,
        possession_id: str,
        shot_value: int,
        landing: tuple[float, float],
    ) -> tuple[bool, PlayerProfile]:
        target_x, target_y = landing
        rebound_targets: dict[str, tuple[float, float]] = {}
        rebound_candidates = self._active_players(offense) + self._active_players(defense)
        for index, player in enumerate(rebound_candidates):
            offset = -1.0 if index % 2 else 1.0
            rebound_targets[player.id] = (target_x + offset, target_y + offset)
        self._run_phase(
            offense,
            defense,
            {player.id: rebound_targets[player.id] for player in self._active_players(offense)},
            {player.id: rebound_targets[player.id] for player in self._active_players(defense)},
            handler=self.players_by_id[self.ball_owner]
            if self.ball_owner is not None
            else self._active_players(offense)[0],
            ticks=8,
        )
        candidates: list[tuple[float, PlayerProfile, bool]] = []
        for team, is_offensive in ((offense, True), (defense, False)):
            for player in self._active_players(team):
                distance = math.hypot(
                    self.bodies[player.id].x - target_x,
                    self.bodies[player.id].y - target_y,
                )
                rating = (
                    player.offensive_rebounding if is_offensive else player.defensive_rebounding
                )
                box_out_advantage = 1.5 if not is_offensive else 0.0
                candidates.append(
                    (distance - rating * 0.025 - box_out_advantage, player, is_offensive)
                )
        best_score = min(candidate[0] for candidate in candidates)
        weights = [
            math.exp(-(score - best_score) / 2.0)
            for score, _player, _is_offensive in candidates
        ]
        _, rebounder, is_offensive = self.rng.choices(
            candidates, weights=weights, k=1
        )[0]
        rebound_team = offense.id if is_offensive else defense.id
        self.player_stats[rebounder.id].rebounds += 1
        self.ball_x, self.ball_y = target_x, target_y
        self.ball_owner = rebounder.id
        self.emit(
            EventType.REBOUND,
            team_id=rebound_team,
            player_id=rebounder.id,
            rebound_type="offensive" if is_offensive else "defensive",
            missed_shot_value=shot_value,
            x=target_x,
            y=target_y,
            possession_id=possession_id,
        )
        return is_offensive, rebounder

    def result(
        self, events: tuple[MatchEvent, ...] | None = None
    ) -> MatchResult:
        return super().result(events)


def _move_body(body: _Body, target: tuple[float, float], max_speed: float) -> None:
    dx, dy = target[0] - body.x, target[1] - body.y
    distance = math.hypot(dx, dy)
    if distance < 0.05:
        body.vx *= 0.5
        body.vy *= 0.5
        return
    desired_speed = min(max_speed, distance / TICK_SECONDS)
    desired_vx, desired_vy = dx / distance * desired_speed, dy / distance * desired_speed
    acceleration = 22.0 * TICK_SECONDS
    body.vx += max(-acceleration, min(acceleration, desired_vx - body.vx))
    body.vy += max(-acceleration, min(acceleration, desired_vy - body.vy))
    speed = math.hypot(body.vx, body.vy)
    if speed > max_speed:
        body.vx = body.vx / speed * max_speed
        body.vy = body.vy / speed * max_speed
    body.x = min(COURT_LENGTH_FEET, max(0.0, body.x + body.vx * TICK_SECONDS))
    body.y = min(COURT_WIDTH_FEET, max(0.0, body.y + body.vy * TICK_SECONDS))


def _distance(left: _Body, right: _Body) -> float:
    return math.hypot(left.x - right.x, left.y - right.y)


def _point_to_segment_distance(
    point: _Body, start_x: float, start_y: float, end_x: float, end_y: float
) -> float:
    dx, dy = end_x - start_x, end_y - start_y
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return math.hypot(point.x - start_x, point.y - start_y)
    fraction = max(
        0.0,
        min(1.0, ((point.x - start_x) * dx + (point.y - start_y) * dy) / length_squared),
    )
    closest_x, closest_y = start_x + fraction * dx, start_y + fraction * dy
    return math.hypot(point.x - closest_x, point.y - closest_y)


def _clamp_probability(value: float) -> float:
    return max(0.0, min(0.75, value))


def _checksum(state: dict[str, object]) -> str:
    return hashlib.sha256(
        json.dumps(state, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class SpatialMatchSession(MatchSession):
    """Checkpointable spatial match execution for autonomous world workers."""

    def __init__(
        self,
        inputs: MatchInputs,
        snapshot: dict[str, object] | None = None,
        *,
        tuning: SpatialTuning | None = None,
    ) -> None:
        if tuning is None and snapshot is not None:
            court = snapshot.get("court_state")
            snapshot_tuning = court.get("tuning") if isinstance(court, dict) else None
            if isinstance(snapshot_tuning, dict):
                tuning = SpatialTuning(**snapshot_tuning)
        self.tuning = tuning or SpatialTuning()
        self._runner = _SpatialMatchRunner(inputs, self.tuning)
        self._restored = snapshot is not None
        if snapshot is not None:
            self._runner.restore(snapshot)

    def advance(self, max_possessions: int = 1) -> MatchProgress:
        return self._runner.advance(max_possessions)

    def snapshot(self) -> dict[str, object]:
        return self._runner.snapshot()

    def result(
        self, events: tuple[MatchEvent, ...] | None = None
    ) -> MatchResult:
        if self._restored and events is None:
            raise RuntimeError("restored sessions require complete events from the event store")
        return self._runner.result(events)


def simulate_spatial_game(
    inputs: MatchInputs,
    *,
    tuning: SpatialTuning | None = None,
) -> MatchResult:
    session = SpatialMatchSession(inputs, tuning=tuning)
    while True:
        progress = session.advance()
        if progress.complete:
            return session.result()
