"use client";

import ArrowForwardRounded from "@mui/icons-material/ArrowForwardRounded";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { GameCard } from "@/components/game-card";
import { PageHeading } from "@/components/page-heading";
import { RoundSelector } from "@/components/round-selector";
import { ScreenSkeleton, SectionSkeleton } from "@/components/screen-skeleton";
import { TeamMark } from "@/components/team-mark";
import { apiUrl, useApiResource, type ApiPage } from "@/lib/api-client";
import {
  mapApiFixture,
  mapApiStandings,
  type ApiFixtureDto,
  type ApiStandingsResponse,
  type ApiWorldDto,
  type GameStatus,
  type Team,
} from "@/lib/basketball-data";

import styles from "./home-screen.module.css";

interface WorldActivity {
  id: number;
  type: string;
  match_id: string;
  occurred_at: string;
  payload: {
    event?: { player_id?: string | null; event_type?: string };
    match_state?: { home_points?: number; away_points?: number };
  };
}

interface WorldActivityResponse {
  data: WorldActivity[];
  stream_cursor: number;
}

const filters: Array<{ value: GameStatus | "all"; label: string }> = [
  { value: "all", label: "All games" },
  { value: "live", label: "Live" },
  { value: "scheduled", label: "Upcoming" },
  { value: "final", label: "Final" },
];

function worldStatusLabel(status: string) {
  const labels: Record<string, string> = {
    running: "Running",
    active: "Running",
    waiting_for_season: "Season pending",
    initializing: "Starting",
    degraded: "Temporarily unavailable",
    stopped: "Paused",
  };
  return labels[status.toLowerCase()] ?? "Status unavailable";
}

function activityLabel(activity: WorldActivity) {
  const labels: Record<string, string> = {
    "match.started": "Match started",
    "period.started": "Period started",
    "period.ended": "Period ended",
    "overtime.started": "Overtime started",
    "score.changed": "Score changed",
    "foul.called": "Foul called",
    "player.disqualified": "Player disqualified",
    substitution: "Substitution",
    turnover: "Turnover",
    "match.finished": "Final result recorded",
  };
  return labels[activity.type] ?? "Game update";
}

export function HomeScreen() {
  const [requestedRound, setRequestedRound] = useState<number | null>(null);
  const [selectedFilter, setSelectedFilter] = useState<GameStatus | "all">("all");
  const standingsResource = useApiResource<ApiStandingsResponse>("/standings");
  const worldResource = useApiResource<ApiWorldDto>("/world", 15_000);
  const roundCount = Math.max(1, worldResource.data?.round_count ?? 1);
  const selectedRound =
    requestedRound ??
    worldResource.data?.current_round?.round_number ??
    worldResource.data?.last_completed_round_number ??
    1;
  const gamesPath = worldResource.data?.current_season_id
    ? `/fixtures?season_id=${encodeURIComponent(worldResource.data.current_season_id)}&round_number=${selectedRound}&limit=100`
    : null;
  const gamesResource = useApiResource<ApiPage<ApiFixtureDto>>(gamesPath, 15_000);
  const activityResource = useApiResource<WorldActivityResponse>("/world/activity?limit=10");
  const [streamedActivity, setStreamedActivity] = useState<WorldActivity[]>([]);
  const [matchUpdates, setMatchUpdates] = useState<
    Record<string, { homeScore?: number; awayScore?: number; status?: GameStatus }>
  >({});
  const [isActivityStreamLive, setIsActivityStreamLive] = useState(false);
  const activityItems = useMemo(() => {
    const items = new Map<number, WorldActivity>();
    for (const activity of activityResource.data?.data ?? []) {
      items.set(activity.id, activity);
    }
    for (const activity of streamedActivity) items.set(activity.id, activity);
    return [...items.values()].sort((first, second) => first.id - second.id).slice(-10);
  }, [activityResource.data, streamedActivity]);

  useEffect(() => {
    if (!activityResource.data) return;
    const source = new EventSource(
      apiUrl(`/world/stream?after=${activityResource.data.stream_cursor}`),
    );
    source.onopen = () => setIsActivityStreamLive(true);
    source.onerror = () => setIsActivityStreamLive(false);
    source.addEventListener("world_activity", (event) => {
      const message = JSON.parse((event as MessageEvent<string>).data) as WorldActivity;
      setStreamedActivity((items) => [...items, message].slice(-20));
      if (!message.match_id || !message.payload.match_state) return;
      const matchState = message.payload.match_state;
      setMatchUpdates((updates) => ({
        ...updates,
        [message.match_id]: {
          homeScore: matchState.home_points ?? updates[message.match_id]?.homeScore,
          awayScore: matchState.away_points ?? updates[message.match_id]?.awayScore,
          status: message.type === "match.started"
            ? "live"
            : message.type === "match.finished"
              ? "final"
              : updates[message.match_id]?.status,
        },
      }));
    });
    return () => {
      source.close();
    };
  }, [activityResource.data]);

  const dayGames = useMemo(
    () => gamesResource.data?.data.map((fixture) => {
      const game = mapApiFixture(fixture);
      const update = matchUpdates[game.id];
      return update
        ? {
            ...game,
            homeScore: update.homeScore ?? game.homeScore,
            awayScore: update.awayScore ?? game.awayScore,
            status: update.status ?? game.status,
          }
        : game;
    }) ?? [],
    [gamesResource.data, matchUpdates],
  );
  const filteredGames =
    selectedFilter === "all"
      ? dayGames
      : dayGames.filter((game) => game.status === selectedFilter);
  const nextGames = dayGames
    .filter((game) => game.status !== "final")
    .slice(0, 3);
  const leaders: Team[] = (standingsResource.data?.data ?? [])
    .map(mapApiStandings)
    .sort(
      (a, b) =>
        (b.wins ?? 0) - (a.wins ?? 0) ||
        ((b.pointsFor ?? 0) - (b.pointsAgainst ?? 0)) -
          ((a.pointsFor ?? 0) - (a.pointsAgainst ?? 0)),
    )
    .slice(0, 3);

  if (worldResource.isLoading || gamesResource.isLoading) {
    return <ScreenSkeleton variant="games" />;
  }

  return (
    <>
      <PageHeading title="Games" />
      {worldResource.data && (
        <p className={styles.worldSummary}>
          World {worldStatusLabel(worldResource.data.status)} · {worldResource.data.active_matches} live
          {" · "}Round {worldResource.data.current_round?.round_number ??
            worldResource.data.last_completed_round_number ?? "—"} of {roundCount}
          {" · "}{worldResource.data.scheduled_fixtures} scheduled
        </p>
      )}
      {worldResource.error && (
        <p role="alert" className={styles.dataError}>World status unavailable: {worldResource.error}</p>
      )}
      <RoundSelector
        round={selectedRound}
        roundCount={roundCount}
        onRoundChange={setRequestedRound}
      />

      <div className={styles.filterRow} role="group" aria-label="Filter games">
        {filters.map((filter) => (
          <button
            className={`${styles.filter} ${selectedFilter === filter.value ? styles.filterActive : ""}`}
            key={filter.value}
            type="button"
            aria-pressed={selectedFilter === filter.value}
            onClick={() => setSelectedFilter(filter.value)}
          >
            {filter.label}
            {filter.value === "live" && (
              <span className={styles.liveCount}>
                {dayGames.filter((game) => game.status === "live").length}
              </span>
            )}
          </button>
        ))}
      </div>

      <div className={styles.contentGrid}>
        <section className={styles.gameList} aria-label={`Games for round ${selectedRound}`}>
          {gamesResource.error ? (
            <div className={styles.emptyState} role="alert">
              <h2>Games could not be loaded</h2>
              <p>{gamesResource.error}</p>
            </div>
          ) : !worldResource.data?.current_season_id ? (
            <div className={styles.emptyState} role={worldResource.error ? "alert" : undefined}>
              <h2>{worldResource.error ? "World status unavailable" : "Season not available"}</h2>
              <p>{worldResource.error ?? "Fixtures will appear when the world has an active season."}</p>
            </div>
          ) : filteredGames.length > 0 ? (
            <div className={styles.cardList}>
              {filteredGames.map((game) => (
                <GameCard game={game} key={game.id} />
              ))}
            </div>
          ) : (
            <div className={styles.emptyState}>
              <span className={styles.emptyMark} aria-hidden="true">
                <Image src="/icon/calender.png" alt="" width={20} height={20} />
              </span>
              <h2>
                {!gamesResource.data?.data.length
                  ? "No games available yet"
                  : `No ${selectedFilter === "all" ? "games" : `${selectedFilter} games`} in this round`}
              </h2>
              <p>
                {!gamesResource.data?.data.length
                  ? "Games will appear here when they become available."
                  : "Choose another virtual round to browse its fixtures."}
              </p>
            </div>
          )}
        </section>

        <aside className={styles.rail} aria-label="League overview">
          <section className={styles.railPanel}>
            <div className={styles.panelHeading}>
              <div>
                <p className={styles.panelEyebrow}>Virtual round {selectedRound}</p>
                <h2>On court next</h2>
              </div>
              <Link href="/schedule" aria-label="View full schedule">
                <ArrowForwardRounded aria-hidden="true" />
              </Link>
            </div>
            <div className={styles.upcomingList}>
              {gamesResource.error ? (
                <p className={styles.railEmpty} role="alert">{gamesResource.error}</p>
              ) : gamesResource.isLoading ? (
                <SectionSkeleton rows={3} compact />
              ) : nextGames.length > 0 ? (
                nextGames.map((game) => {
                  const home = game.homeTeam;
                  const away = game.awayTeam;
                  if (!home || !away) return null;
                  return (
                    <div className={styles.upcomingItem} key={game.id}>
                      <span className={styles.upcomingTime}>
                        {game.status === "live" ? "LIVE" : `Round ${selectedRound}`}
                      </span>
                      <div className={styles.upcomingTeams}>
                        <span>
                          <TeamMark teamId={away.id} size={19} />
                          {away.abbreviation}
                        </span>
                        <span>
                          <TeamMark teamId={home.id} size={19} />
                          {home.abbreviation}
                        </span>
                      </div>
                      <span className={styles.upcomingVenue}>{game.venue}</span>
                    </div>
                  );
                })
              ) : (
                <p className={styles.railEmpty}>
                  No remaining games in this round.
                </p>
              )}
            </div>
          </section>

          <section className={styles.railPanel}>
            <div className={styles.panelHeading}>
              <div>
                <h2>Standings leaders</h2>
              </div>
              <Link href="/standings" aria-label="View standings">
                <ArrowForwardRounded aria-hidden="true" />
              </Link>
            </div>
            {standingsResource.error ? (
              <p className={styles.railEmpty} role="alert">{standingsResource.error}</p>
            ) : leaders.length > 0 ? (
              <div className={styles.leaderList}>
                {leaders.map((team, index) => (
                  <div className={styles.leaderRow} key={team.id}>
                    <span className={styles.leaderRank}>{String(index + 1).padStart(2, "0")}</span>
                    <TeamMark teamId={team.id} size={25} />
                    <span className={styles.leaderName}>{team.abbreviation}</span>
                    <span className={styles.leaderRecord}>
                      {team.wins ?? 0}–{team.losses ?? 0}
                    </span>
                  </div>
                ))}
              </div>
            ) : standingsResource.isLoading ? (
              <SectionSkeleton rows={3} compact />
            ) : (
              <p className={styles.railEmpty}>
                Standings leaders will appear when standings are available.
              </p>
            )}
            <Link className={styles.tableLink} href="/standings">
              Full standings <ArrowForwardRounded aria-hidden="true" />
            </Link>
          </section>
          <section className={styles.railPanel} aria-label="Recent game activity">
            <div className={styles.panelHeading}>
              <div>
                <h2>Recent activity</h2>
              </div>
                {isActivityStreamLive && (
                  <span className={styles.activityConnection} aria-label="Live updates">
                    Live
                  </span>
                )}
            </div>
            {activityResource.error ? (
              <p className={styles.railEmpty} role="alert">{activityResource.error}</p>
            ) : activityResource.isLoading ? (
              <SectionSkeleton rows={3} compact />
            ) : activityItems.length ? (
              <ol className={styles.activityList}>
                {activityItems.slice().reverse().map((activity) => (
                  <li className={styles.activityItem} key={activity.id}>
                    <span>{activityLabel(activity)}</span>
                    <Link href={`/matches/${activity.match_id}`}>
                      {activity.payload.match_state
                        ? `${activity.payload.match_state.away_points ?? 0} - ${activity.payload.match_state.home_points ?? 0}`
                        : "View match"}
                    </Link>
                  </li>
                ))}
              </ol>
            ) : (
              <p className={styles.railEmpty}>Game activity will appear as games progress.</p>
            )}
          </section>
        </aside>
      </div>
    </>
  );
}
