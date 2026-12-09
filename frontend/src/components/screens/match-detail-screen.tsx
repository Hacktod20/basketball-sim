"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import { ScreenSkeleton, SectionSkeleton } from "@/components/screen-skeleton";
import { TeamMark } from "@/components/team-mark";
import { apiUrl, fetchApi, useApiResource } from "@/lib/api-client";
import {
  addDateKeyDays,
  dateKeyInTimeZone,
  mapApiFixture,
  type ApiBoxScoreResponse,
  type ApiMatchEvent,
  type ApiMatchEventsResponse,
  type ApiMatchSnapshot,
  type ApiMatchUpdate,
  type Game,
  type Team,
} from "@/lib/basketball-data";
import { getLivePeriodName } from "@/lib/game-clock";
import { useUserTimeZone } from "@/lib/use-user-time-zone";

import styles from "./match-detail-screen.module.css";

type MatchTab = "Summary" | "Player stats" | "Team stats" | "Match history";

type LeadTrend = "widened" | "narrowed" | "changed" | "steady" | "tied";

interface MatchHistoryPlay {
  eventId: string;
  period: number;
  awayScore: number;
  homeScore: number;
  leaderId: string | null;
  leadMargin: number;
  leadTrend: LeadTrend;
}

interface TeamStatistics {
  fieldGoals: string;
  threes: string;
  freeThrows: string;
  rebounds: number;
  assists: number;
  turnovers: number;
  fouls: number;
}

interface TeamRosterResponse {
  roster: Array<{
    id: string;
    name: string;
    position: string | null;
  }>;
}

const EMPTY_BOX_SCORE: ApiBoxScoreResponse["data"] = [];

function formatGameDateTime(game: Game, timeZone: string) {
  const date = new Date(game.tipoffAt);
  const dateKey = dateKeyInTimeZone(date, timeZone);
  const todayKey = dateKeyInTimeZone(new Date(), timeZone);
  const dateLabel =
    dateKey === todayKey
      ? "Today"
      : dateKey === addDateKeyDays(todayKey, 1)
        ? "Tomorrow"
        : new Intl.DateTimeFormat("en-US", {
            month: "numeric",
            day: "numeric",
            timeZone,
          }).format(date);
  const timeLabel = new Intl.DateTimeFormat("en-US", {
    hour: "numeric",
    minute: "2-digit",
    timeZone,
  }).format(date);
  return `${dateLabel} at ${timeLabel}`;
}

function gameFromSnapshot(
  snapshot: ApiMatchSnapshot,
  timeZone: string,
): Game {
  const match = snapshot.match;
  return mapApiFixture({
    id: match.fixture_id,
    season_id: match.season_id,
    stage: match.stage,
    round_number: match.round_number,
    status: match.status,
    tipoff_at: match.tipoff_at,
    home_team: match.home_team,
    away_team: match.away_team,
    match: {
      id: match.id,
      status: match.status,
      home_points: match.home_points,
      away_points: match.away_points,
      period: match.period,
      game_clock_remaining_seconds: match.game_clock_remaining_seconds,
      event_sequence: match.event_sequence,
      period_scores: match.period_scores,
    },
  }, timeZone);
}

function formatMinutes(seconds: number) {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

function buildTeamStatistics(
  rows: ApiBoxScoreResponse["data"],
  teamId: string,
): TeamStatistics {
  const totals = rows
    .filter((row) => row.team_id === teamId)
    .reduce(
      (sum, row) => ({
        fieldGoalsMade: sum.fieldGoalsMade + row.field_goals_made,
        fieldGoalsAttempted: sum.fieldGoalsAttempted + row.field_goals_attempted,
        threesMade: sum.threesMade + row.three_pointers_made,
        threesAttempted: sum.threesAttempted + row.three_pointers_attempted,
        freeThrowsMade: sum.freeThrowsMade + row.free_throws_made,
        freeThrowsAttempted: sum.freeThrowsAttempted + row.free_throws_attempted,
        rebounds: sum.rebounds + row.rebounds,
        assists: sum.assists + row.assists,
        turnovers: sum.turnovers + row.turnovers,
        fouls: sum.fouls + row.personal_fouls,
      }),
      {
        fieldGoalsMade: 0,
        fieldGoalsAttempted: 0,
        threesMade: 0,
        threesAttempted: 0,
        freeThrowsMade: 0,
        freeThrowsAttempted: 0,
        rebounds: 0,
        assists: 0,
        turnovers: 0,
        fouls: 0,
      },
    );
  return {
    fieldGoals: `${totals.fieldGoalsMade}/${totals.fieldGoalsAttempted}`,
    threes: `${totals.threesMade}/${totals.threesAttempted}`,
    freeThrows: `${totals.freeThrowsMade}/${totals.freeThrowsAttempted}`,
    rebounds: totals.rebounds,
    assists: totals.assists,
    turnovers: totals.turnovers,
    fouls: totals.fouls,
  };
}

function buildMatchHistory(
  events: ApiMatchEvent[],
  awayTeamId: string,
  homeTeamId: string,
): MatchHistoryPlay[] {
  let awayScore = 0;
  let homeScore = 0;
  let previousLeaderId: string | null = null;
  let previousMargin = 0;
  const history: MatchHistoryPlay[] = [];

  for (const event of events) {
    if (event.points <= 0 || event.period <= 0 || !event.team_id) continue;
    if (event.team_id === awayTeamId) {
      awayScore += event.points;
    } else if (event.team_id === homeTeamId) {
      homeScore += event.points;
    } else {
      continue;
    }

    const leadMargin = Math.abs(awayScore - homeScore);
    const leaderId =
      awayScore > homeScore
        ? awayTeamId
        : homeScore > awayScore
          ? homeTeamId
          : null;
    let leadTrend: LeadTrend;
    if (leaderId === null) {
      leadTrend = "tied";
    } else if (previousLeaderId !== null && leaderId !== previousLeaderId) {
      leadTrend = "changed";
    } else if (leadMargin > previousMargin) {
      leadTrend = "widened";
    } else if (leadMargin < previousMargin) {
      leadTrend = "narrowed";
    } else {
      leadTrend = "steady";
    }

    history.push({
      eventId: event.event_id,
      period: event.period,
      awayScore,
      homeScore,
      leaderId,
      leadMargin,
      leadTrend,
    });
    previousLeaderId = leaderId;
    previousMargin = leadMargin;
  }

  return history;
}

function TeamBlock({ team }: { team: Team }) {
  return (
    <div className={styles.teamBlock}>
      <span className={styles.teamLogo}>
        <TeamMark teamId={team.id} size={52} />
      </span>
      <span className={styles.teamName}>{team.name}</span>
    </div>
  );
}

function ScoreSummary({ game, away, home }: { game: Game; away: Team; home: Team }) {
  const periods = (game.periods ?? [])
    .filter((period) => Number.isInteger(period.period) && period.period > 0)
    .sort((a, b) => a.period - b.period);
  const periodLabel = (period: number) =>
    period <= 4 ? `Q${period}` : `OT${period - 4}`;
  return (
    <section
      className={`${styles.summaryScore} ${game.status === "live" ? styles.summaryScoreLive : ""}`}
      aria-labelledby="summary-score-title"
    >
      <h2 className={styles.summaryScoreTitle} id="summary-score-title">Score summary</h2>
      <div className={styles.tableScroll}>
        <table className={styles.scoreTable}>
          <caption className={styles.visuallyHidden}>Team score summary</caption>
          <thead>
            <tr>
              <th scope="col">Team</th>
              <th scope="col">Score</th>
              {periods.map((period) => (
                <th key={period.period} scope="col">{periodLabel(period.period)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {[
              { team: away, side: "away" as const, score: game.awayScore },
              { team: home, side: "home" as const, score: game.homeScore },
            ].map(({ team, side, score }) => (
              <tr key={team.id}>
                <th scope="row">{team.name}</th>
                <td className={styles.totalScore}>{score ?? "—"}</td>
                {periods.map((period) => (
                  <td key={period.period}>{period[side] ?? "—"}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function StatComparisonRow({
  label,
  awayValue,
  homeValue,
}: {
  label: string;
  awayValue: string | number;
  homeValue: string | number;
}) {
  return (
    <div className={styles.statComparison} role="group" aria-label={`${label}: ${awayValue} away, ${homeValue} home`}>
      <div className={styles.statLabels}>
        <span className={styles.statValue}>{awayValue}</span>
        <span className={styles.statName}>{label}</span>
        <span className={styles.statValue}>{homeValue}</span>
      </div>
    </div>
  );
}

export function MatchDetailScreen({ matchId }: { matchId: string }) {
  const timeZone = useUserTimeZone();
  const matchPath = `/matches/${encodeURIComponent(matchId)}`;
  const snapshotResource = useApiResource<ApiMatchSnapshot>(matchPath);
  const currentMatch = snapshotResource.data?.match;
  const [extraEvents, setExtraEvents] = useState<ApiMatchEvent[]>([]);
  const [streamEvents, setStreamEvents] = useState<ApiMatchEvent[]>([]);
  const [liveState, setLiveState] = useState<ApiMatchUpdate["match_state"]>();
  const [isStreamLive, setIsStreamLive] = useState(false);
  const [nextEventCursorOverride, setNextEventCursorOverride] = useState<
    number | null | undefined
  >();
  const [loadError, setLoadError] = useState<string>();
  const [loadingMore, setLoadingMore] = useState(false);
  const cursorRef = useRef(0);
  const matchRef = useRef(currentMatch);
  const snapshotReloadRef = useRef(snapshotResource.reload);
  const boxReloadRef = useRef<() => void>(() => undefined);

  useEffect(() => {
    matchRef.current = currentMatch;
  }, [currentMatch]);

  useEffect(() => {
    snapshotReloadRef.current = snapshotResource.reload;
  }, [snapshotResource.reload]);

  const match = useMemo(() => {
    if (!currentMatch) return undefined;
    return liveState ? { ...currentMatch, ...liveState } : currentMatch;
  }, [currentMatch, liveState]);
  const game = useMemo(
    () => snapshotResource.data ? gameFromSnapshot({
      schema_version: 1,
      match: {
        ...snapshotResource.data.match,
        ...(liveState ?? {}),
      },
    }, timeZone) : undefined,
    [snapshotResource.data, liveState, timeZone],
  );
  const hasBoxScore = Boolean(match && match.event_sequence > 0);
  const boxScoreResource = useApiResource<ApiBoxScoreResponse>(
    hasBoxScore ? `${matchPath}/box-score` : null,
  );
  const eventsResource = useApiResource<ApiMatchEventsResponse>(
    hasBoxScore ? `${matchPath}/events?limit=100` : null,
  );
  const boxScore = boxScoreResource.data?.data ?? EMPTY_BOX_SCORE;
  const events = useMemo(() => {
    const bySequence = new Map<number, ApiMatchEvent>();
    for (const event of eventsResource.data?.data ?? []) {
      bySequence.set(event.sequence, event);
    }
    for (const event of extraEvents) bySequence.set(event.sequence, event);
    for (const event of streamEvents) bySequence.set(event.sequence, event);
    return [...bySequence.values()].sort((first, second) => first.sequence - second.sequence);
  }, [eventsResource.data, extraEvents, streamEvents]);
  const nextEventCursor =
    nextEventCursorOverride !== undefined
      ? nextEventCursorOverride
      : eventsResource.data?.pagination.next_cursor ?? null;
  const homeTeam = game?.homeTeam;
  const awayTeam = game?.awayTeam;
  const activeLineups = useMemo(() => {
    const lineups: Record<string, string[]> = {};
    for (const [teamId, playerIds] of Object.entries(
      match?.active_lineups ?? {},
    )) {
      lineups[teamId] = [...playerIds];
    }
    for (const event of streamEvents) {
      if (
        event.event_type !== "SUBSTITUTION" ||
        !event.team_id ||
        !event.player_id
      ) continue;
      const current = lineups[event.team_id] ?? [];
      const outgoingPlayerId = event.details.outgoing_player_id;
      if (typeof outgoingPlayerId !== "string") continue;
      const next = current.filter((playerId) => playerId !== outgoingPlayerId);
      if (!next.includes(event.player_id)) next.push(event.player_id);
      lineups[event.team_id] = next;
    }
    return lineups;
  }, [match?.active_lineups, streamEvents]);
  const homeLineupIds = homeTeam
    ? activeLineups[homeTeam.id] ?? []
    : [];
  const awayLineupIds = awayTeam
    ? activeLineups[awayTeam.id] ?? []
    : [];
  const homeRosterResource = useApiResource<TeamRosterResponse>(
    match && homeTeam && homeLineupIds.length > 0
      ? `/teams/${encodeURIComponent(homeTeam.id)}?season_id=${encodeURIComponent(match.season_id)}`
      : null,
  );
  const awayRosterResource = useApiResource<TeamRosterResponse>(
    match && awayTeam && awayLineupIds.length > 0
      ? `/teams/${encodeURIComponent(awayTeam.id)}?season_id=${encodeURIComponent(match.season_id)}`
      : null,
  );
  const lineupPlayers = useMemo(() => {
    const players = new Map<string, { name: string; position: string | null }>();
    for (const player of [
      ...(homeRosterResource.data?.roster ?? []),
      ...(awayRosterResource.data?.roster ?? []),
    ]) {
      players.set(player.id, { name: player.name, position: player.position });
    }
    for (const player of boxScore) {
      players.set(player.player_id, {
        name: player.player_name,
        position: player.position,
      });
    }
    return players;
  }, [awayRosterResource.data, boxScore, homeRosterResource.data]);
  const hasLineups = homeLineupIds.length > 0 || awayLineupIds.length > 0;
  const hasUnresolvedLineupPlayer = [...homeLineupIds, ...awayLineupIds]
    .some((playerId) => !lineupPlayers.has(playerId));
  const lineupLoading =
    boxScoreResource.isLoading ||
    homeRosterResource.isLoading ||
    awayRosterResource.isLoading;
  const lineupError =
    homeRosterResource.error ||
    awayRosterResource.error ||
    boxScoreResource.error;
  const homeStats = useMemo(
    () => homeTeam ? buildTeamStatistics(boxScore, homeTeam.id) : undefined,
    [boxScore, homeTeam],
  );
  const awayStats = useMemo(
    () => awayTeam ? buildTeamStatistics(boxScore, awayTeam.id) : undefined,
    [boxScore, awayTeam],
  );
  const history = useMemo(
    () => awayTeam && homeTeam
      ? buildMatchHistory(events, awayTeam.id, homeTeam.id)
      : [],
    [awayTeam, events, homeTeam],
  );
  const historyPeriods = useMemo(() => {
    const periods = new Set<number>();
    for (const period of game?.periods ?? []) {
      if (period.period > 0) periods.add(period.period);
    }
    for (const event of events) {
      if (event.period > 0) periods.add(event.period);
    }
    if (game?.period && game.period > 0) periods.add(game.period);
    return [...periods].sort((first, second) => first - second);
  }, [events, game]);
  const [selectedHistoryPeriod, setSelectedHistoryPeriod] = useState<number>();
  const activeHistoryPeriod = historyPeriods.includes(selectedHistoryPeriod ?? -1)
    ? selectedHistoryPeriod
    : historyPeriods[historyPeriods.length - 1];
  const periodHistory = history.filter(
    (play) => play.period === activeHistoryPeriod,
  );
  const [activeTab, setActiveTab] = useState<MatchTab>("Summary");

  useEffect(() => {
    boxReloadRef.current = boxScoreResource.reload;
  }, [boxScoreResource.reload]);

  useEffect(() => {
    const streamMatch = matchRef.current;
    if (
      !streamMatch
      || streamMatch.status === "finished"
      || streamMatch.status === "failed"
    ) return;
    cursorRef.current = streamMatch.event_sequence;
    const source = new EventSource(
      apiUrl(`${matchPath}/stream?after=${streamMatch.event_sequence}`),
    );
    source.onopen = () => setIsStreamLive(true);
    source.onerror = () => setIsStreamLive(false);
    source.addEventListener("match_update", (rawEvent) => {
      const update = JSON.parse((rawEvent as MessageEvent<string>).data) as ApiMatchUpdate;
      const freshEvents = update.events.filter(
        (event) => event.sequence > cursorRef.current,
      );
      if (!freshEvents.length) return;
      if (freshEvents[0]?.sequence !== cursorRef.current + 1) {
        source.close();
        setIsStreamLive(false);
        setLiveState(undefined);
        setStreamEvents([]);
        setExtraEvents([]);
        setNextEventCursorOverride(undefined);
        snapshotReloadRef.current();
        boxReloadRef.current();
        return;
      }
      if (freshEvents.some(
        (event, index) =>
          index > 0 && event.sequence !== freshEvents[index - 1]!.sequence + 1,
      )) {
        source.close();
        setIsStreamLive(false);
        setLiveState(undefined);
        setStreamEvents([]);
        setExtraEvents([]);
        setNextEventCursorOverride(undefined);
        snapshotReloadRef.current();
        boxReloadRef.current();
        return;
      }
      cursorRef.current = freshEvents[freshEvents.length - 1]?.sequence ?? cursorRef.current;
      setLiveState(update.match_state);
      setStreamEvents((current) => [...current, ...freshEvents]);
      boxReloadRef.current();
    });
    source.addEventListener("reset", () => {
      source.close();
      setIsStreamLive(false);
      setLiveState(undefined);
      setStreamEvents([]);
      setExtraEvents([]);
      setNextEventCursorOverride(undefined);
      snapshotReloadRef.current();
      boxReloadRef.current();
    });
    source.addEventListener("stream_error", () => {
      setIsStreamLive(false);
    });
    return () => source.close();
  }, [match?.id, match?.status, matchPath]);

  async function loadMoreEvents() {
    if (nextEventCursor === null || loadingMore) return;
    setLoadingMore(true);
    setLoadError(undefined);
    try {
      const page = await fetchApi<ApiMatchEventsResponse>(
        `${matchPath}/events?after=${nextEventCursor}&limit=100`,
      );
      setExtraEvents((current) => [...current, ...page.data]);
      setNextEventCursorOverride(page.pagination.next_cursor);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Could not load more events");
    } finally {
      setLoadingMore(false);
    }
  }

  if (snapshotResource.error) {
    return (
      <section className={styles.detailSurface} role="alert">
        <h1>Match could not be loaded</h1>
        <p>{snapshotResource.error}</p>
        <Link href="/">Back to games</Link>
      </section>
    );
  }
  if (snapshotResource.isLoading || !game || !match || !homeTeam || !awayTeam) {
    return <ScreenSkeleton variant="match" />;
  }

  const statusLabel = game.status === "live"
    ? `${getLivePeriodName(game.period)} · ${game.clock ?? "—"}`
    : game.status === "final" ? "Finished" : "Scheduled";

  return (
    <section className={styles.detailSurface} aria-label={`${awayTeam.name} vs ${homeTeam.name} match`}>
      <h1 className={styles.visuallyHidden}>{awayTeam.name} vs {homeTeam.name}</h1>
      <div className={styles.scoreboard}>
        <TeamBlock team={awayTeam} />
        <div className={styles.scoreCenter}>
          <span className={styles.gameDate}>{formatGameDateTime(game, timeZone)}</span>
          <strong className={`${styles.score} ${game.status === "live" ? styles.liveScore : ""}`}>
            {game.awayScore ?? "—"} - {game.homeScore ?? "—"}
          </strong>
          <span className={`${styles.gameStatus} ${game.status === "live" ? styles.liveStatus : ""}`}>
            {statusLabel}
          </span>
          {game.status === "live" && isStreamLive && (
            <span className={styles.connectionState} aria-label="Live updates">
              Live
            </span>
          )}
        </div>
        <TeamBlock team={homeTeam} />
      </div>

      <nav className={styles.mainTabs} aria-label="Match sections">
        {(
          ["Summary", "Player stats", "Team stats", "Match history"] as const
        ).map((tab) => (
          <button
            className={`${styles.mainTab} ${activeTab === tab ? styles.mainTabActive : ""}`}
            key={tab}
            type="button"
            aria-pressed={activeTab === tab}
            onClick={() => setActiveTab(tab)}
          >
            {tab}
          </button>
        ))}
      </nav>

      {activeTab === "Summary" && (
        <>
          <ScoreSummary game={game} away={awayTeam} home={homeTeam} />
          {hasLineups && (
            <section className={styles.lineupPanel} aria-label="Match lineups">
              <h2>
                {game.status === "live"
                  ? "Players on court"
                  : game.status === "final"
                    ? "Lineups at the final whistle"
                    : "Lineups"}
              </h2>
              {[awayTeam, homeTeam].map((team) => (
                <div className={styles.lineupRow} key={team.id}>
                  <strong>{team.name}</strong>
                  <ul className={styles.lineupPlayers}>
                    {(activeLineups[team.id] ?? [])
                      .map((playerId) => {
                        const player = lineupPlayers.get(playerId);
                        return (
                          <li className={styles.lineupPlayer} key={playerId}>
                            {player ? (
                              <>
                                <Link href={`/players/${playerId}`}>{player.name}</Link>
                                {player.position && (
                                  <span className={styles.lineupPosition}>
                                    {player.position}
                                  </span>
                                )}
                              </>
                            ) : (
                              <span>
                                {lineupLoading ? (
                                  <span
                                    className={styles.lineupNameSkeleton}
                                    aria-label="Loading player details"
                                  />
                                ) : "Player name unavailable"}
                              </span>
                            )}
                          </li>
                        );
                      })}
                  </ul>
                </div>
              ))}
              {hasUnresolvedLineupPlayer && lineupError && (
                <p className={styles.lineupError} role="alert">
                  Could not load every lineup name: {lineupError}
                </p>
              )}
            </section>
          )}
        </>
      )}

      {activeTab === "Player stats" && (
        <section className={styles.statsPanel} aria-label="Player box score">
          {boxScoreResource.error ? (
            <p className={styles.statsDataMessage} role="alert">{boxScoreResource.error}</p>
          ) : boxScoreResource.isLoading ? (
            <SectionSkeleton rows={6} />
          ) : boxScore.length ? (
            <div className={styles.tableScroll}>
              <table className={styles.boxScoreTable}>
                <thead>
                  <tr>
                    <th scope="col">Player</th><th scope="col">MIN</th>
                    <th scope="col">PTS</th><th scope="col">FG</th>
                    <th scope="col">3P</th><th scope="col">FT</th>
                    <th scope="col">REB</th><th scope="col">AST</th>
                    <th scope="col">TO</th><th scope="col">PF</th>
                  </tr>
                </thead>
                <tbody>
                  {boxScore.map((player) => (
                    <tr key={player.player_id}>
                      <th scope="row">
                        <Link href={`/players/${player.player_id}`}>{player.player_name}</Link>
                        <small>{player.team_name}</small>
                      </th>
                      <td>{formatMinutes(player.minutes_seconds)}</td>
                      <td>{player.points}</td>
                      <td>{player.field_goals_made}/{player.field_goals_attempted}</td>
                      <td>{player.three_pointers_made}/{player.three_pointers_attempted}</td>
                      <td>{player.free_throws_made}/{player.free_throws_attempted}</td>
                      <td>{player.rebounds}</td><td>{player.assists}</td>
                      <td>{player.turnovers}</td><td>{player.personal_fouls}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className={styles.statsDataMessage}>No player box score is available yet.</p>
          )}
        </section>
      )}

      {activeTab === "Team stats" && (
        <section className={styles.statsPanel} aria-label="Team statistics">
          {boxScoreResource.error ? (
            <p className={styles.statsDataMessage} role="alert">{boxScoreResource.error}</p>
          ) : boxScoreResource.isLoading ? (
            <SectionSkeleton rows={7} />
          ) : homeStats && awayStats ? (
            <div className={styles.statGroups}>
              <section className={styles.statGroup} aria-label="Team box score totals">
                <h2 className={styles.statGroupTitle}>Team totals</h2>
                {([
                  ["Field goals", awayStats.fieldGoals, homeStats.fieldGoals],
                  ["Three-pointers", awayStats.threes, homeStats.threes],
                  ["Free throws", awayStats.freeThrows, homeStats.freeThrows],
                  ["Rebounds", awayStats.rebounds, homeStats.rebounds],
                  ["Assists", awayStats.assists, homeStats.assists],
                  ["Turnovers", awayStats.turnovers, homeStats.turnovers],
                  ["Personal fouls", awayStats.fouls, homeStats.fouls],
                ] as const).map(([label, awayValue, homeValue]) => (
                  <StatComparisonRow
                    key={label}
                    label={label}
                    awayValue={awayValue}
                    homeValue={homeValue}
                  />
                ))}
              </section>
            </div>
          ) : (
            <p className={styles.statsDataMessage}>Team statistics are not available yet.</p>
          )}
        </section>
      )}

      {activeTab === "Match history" && (
        <section className={styles.matchHistory} aria-label="Match history">
          {eventsResource.error ? (
            <p className={styles.statsDataMessage} role="alert">{eventsResource.error}</p>
          ) : eventsResource.isLoading ? (
            <SectionSkeleton rows={6} />
          ) : historyPeriods.length ? (
            <>
              {loadError && <p className={styles.statsDataMessage} role="alert">{loadError}</p>}
              <div className={styles.historyHeading}>
                <h2>Point by point</h2>
                <span>Lead advantage</span>
              </div>
              <div
                className={styles.historyPeriods}
                role="group"
                aria-label="Choose a quarter"
              >
                {historyPeriods.map((period) => (
                  <button
                    className={`${styles.historyPeriod} ${period === activeHistoryPeriod ? styles.historyPeriodActive : ""}`}
                    key={period}
                    type="button"
                    aria-pressed={period === activeHistoryPeriod}
                    onClick={() => setSelectedHistoryPeriod(period)}
                  >
                    {getLivePeriodName(period)}
                  </button>
                ))}
              </div>
              {periodHistory.length ? (
                <ol
                  className={styles.historyList}
                  aria-label={`${getLivePeriodName(activeHistoryPeriod)} score history`}
                >
                  {periodHistory.map((play) => {
                    const leadingTeam =
                      play.leaderId === awayTeam.id
                        ? awayTeam
                        : play.leaderId === homeTeam.id
                          ? homeTeam
                          : undefined;
                    const leadClass =
                      play.leadTrend === "widened"
                        ? styles.historyLeadWidened
                        : play.leadTrend === "narrowed"
                          ? styles.historyLeadNarrowed
                          : play.leadTrend === "changed"
                            ? styles.historyLeadChanged
                            : "";
                    return (
                      <li
                        className={styles.historyRow}
                        key={play.eventId}
                        aria-label={`${getLivePeriodName(play.period)}. ${awayTeam.name} ${play.awayScore}, ${homeTeam.name} ${play.homeScore}. ${leadingTeam ? `${leadingTeam.name} leads by ${play.leadMargin} points.` : "Game tied."}`}
                      >
                        <span className={styles.historyScore} aria-hidden="true">
                          <strong className={play.leaderId === awayTeam.id ? styles.historyScoreLeader : ""}>
                            {play.awayScore}
                          </strong>
                          <span>-</span>
                          <strong className={play.leaderId === homeTeam.id ? styles.historyScoreLeader : ""}>
                            {play.homeScore}
                          </strong>
                        </span>
                        <span className={`${styles.historyLead} ${leadClass}`} aria-hidden="true">
                          <strong>{leadingTeam ? `+${play.leadMargin}` : "TIE"}</strong>
                          {leadingTeam && <small>{leadingTeam.abbreviation}</small>}
                        </span>
                      </li>
                    );
                  })}
                </ol>
              ) : (
                <p className={styles.statsDataMessage}>No scoring plays in this quarter yet.</p>
              )}
              {nextEventCursor !== null && (
                <button
                  className={styles.loadMore}
                  type="button"
                  disabled={loadingMore}
                  onClick={() => void loadMoreEvents()}
                >
                  {loadingMore ? "Loading history…" : "Load more history"}
                </button>
              )}
            </>
          ) : (
            <p className={styles.statsDataMessage}>Match history will appear when the game starts.</p>
          )}
        </section>
      )}
    </section>
  );
}
