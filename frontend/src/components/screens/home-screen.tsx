"use client";

import ArrowBackIosNewRounded from "@mui/icons-material/ArrowBackIosNewRounded";
import ArrowForwardIosRounded from "@mui/icons-material/ArrowForwardIosRounded";
import ArrowForwardRounded from "@mui/icons-material/ArrowForwardRounded";
import Image from "next/image";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { GameCard } from "@/components/game-card";
import { PageHeading } from "@/components/page-heading";
import { ScreenSkeleton, SectionSkeleton } from "@/components/screen-skeleton";
import { TeamMark } from "@/components/team-mark";
import { apiUrl, useApiResource, type ApiPage } from "@/lib/api-client";
import {
  addDateKeyDays,
  dateFromDateKey,
  dateKeyInTimeZone,
  mapApiFixture,
  mapApiStandings,
  type ApiFixtureDto,
  type ApiSeasonDto,
  type ApiStandingsResponse,
  type GameStatus,
  type Team,
  earliestSeasonDate,
} from "@/lib/basketball-data";
import { useUserTimeZone } from "@/lib/use-user-time-zone";

import styles from "./home-screen.module.css";

interface WorldStatus {
  status: string;
  simulation_time: string;
  active_matches: number;
  scheduled_fixtures: number;
  completed_matches: number;
}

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

function dateLabel(dateValue: string, timeZone: string) {
  const date = dateFromDateKey(dateValue, timeZone);
  return new Intl.DateTimeFormat("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    timeZone,
  }).format(date);
}

function moveDate(dateValue: string, days: number) {
  return addDateKeyDays(dateValue, days);
}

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
  const timeZone = useUserTimeZone();
  const [requestedDate, setRequestedDate] = useState<string | null>(null);
  const [selectedFilter, setSelectedFilter] = useState<GameStatus | "all">("all");
  const standingsResource = useApiResource<ApiStandingsResponse>("/standings");
  const seasonsResource = useApiResource<ApiPage<ApiSeasonDto>>("/seasons");
  const minimumDate = useMemo(
    () => earliestSeasonDate(seasonsResource.data?.data ?? [], timeZone),
    [seasonsResource.data, timeZone],
  );
  const minimumDateKey = minimumDate
    ? dateKeyInTimeZone(minimumDate, timeZone)
    : undefined;
  const requestedDateKey =
    requestedDate ?? dateKeyInTimeZone(new Date(), timeZone);
  const selectedDate =
    minimumDateKey && requestedDateKey < minimumDateKey
      ? minimumDateKey
      : requestedDateKey;
  const dateQuery = `date=${selectedDate}&timezone=${encodeURIComponent(timeZone)}&limit=100`;
  const gamesResource = useApiResource<ApiPage<ApiFixtureDto>>(`/fixtures?${dateQuery}`);
  const upcomingResource = useApiResource<ApiPage<ApiFixtureDto>>(
    `/fixtures?status=scheduled&from=${selectedDate}&timezone=${encodeURIComponent(timeZone)}&limit=3`,
  );
  const worldResource = useApiResource<WorldStatus>("/world");
  const activityResource = useApiResource<WorldActivityResponse>("/world/activity?limit=10");
  const [streamedActivity, setStreamedActivity] = useState<WorldActivity[]>([]);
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
    });
    return () => source.close();
  }, [activityResource.data]);

  const dates = useMemo(
    () => {
      const startDate = moveDate(selectedDate, -2);
      const firstDate =
        minimumDateKey && startDate < minimumDateKey
          ? minimumDateKey
          : startDate;
      return Array.from({ length: 5 }, (_, index) => {
        const value = moveDate(firstDate, index);
        const date = dateFromDateKey(value, timeZone);
        return {
          value,
          weekday: new Intl.DateTimeFormat("en-US", {
            weekday: "short",
            timeZone,
          })
            .format(date)
            .toUpperCase(),
          day: new Intl.DateTimeFormat("en-US", {
            day: "2-digit",
            timeZone,
          }).format(date),
        };
      });
    },
    [minimumDateKey, selectedDate, timeZone],
  );
  const dayGames = useMemo(
    () =>
      gamesResource.data?.data.map((fixture) => mapApiFixture(fixture, timeZone)) ?? [],
    [gamesResource.data, timeZone],
  );
  const filteredGames =
    selectedFilter === "all"
      ? dayGames
      : dayGames.filter((game) => game.status === selectedFilter);
  const activeDateIndex = dates.findIndex((date) => date.value === selectedDate);
  const nextGames =
    upcomingResource.data?.data.map((fixture) => mapApiFixture(fixture, timeZone)) ?? [];
  const localTimeZoneLabel =
    new Intl.DateTimeFormat("en", {
      timeZone,
      timeZoneName: "short",
    })
      .formatToParts(new Date())
      .find((part) => part.type === "timeZoneName")?.value ?? timeZone;
  const leaders: Team[] = (standingsResource.data?.data ?? [])
    .map(mapApiStandings)
    .sort(
      (a, b) =>
        (b.wins ?? 0) - (a.wins ?? 0) ||
        ((b.pointsFor ?? 0) - (b.pointsAgainst ?? 0)) -
          ((a.pointsFor ?? 0) - (a.pointsAgainst ?? 0)),
    )
    .slice(0, 3);

  if (gamesResource.isLoading) return <ScreenSkeleton variant="games" />;

  return (
    <>
      <PageHeading title="Games" />
      {worldResource.data && (
        <p className={styles.worldSummary}>
          World {worldStatusLabel(worldResource.data.status)} · {worldResource.data.active_matches} live
          {" · "}{worldResource.data.scheduled_fixtures} scheduled
        </p>
      )}
      {worldResource.error && (
        <p role="alert" className={styles.dataError}>World status unavailable: {worldResource.error}</p>
      )}
      {seasonsResource.error && (
        <p role="alert" className={styles.dataError}>
          Could not load the available date range: {seasonsResource.error}
        </p>
      )}
      <section className={styles.datePanel} aria-label="Choose game date">
        <div className={styles.dateHeading}>
          <div className={styles.dateTitle}>
            <Image src="/icon/calender.png" alt="" width={17} height={17} />
            <span>{dateLabel(selectedDate, timeZone)}</span>
          </div>
          <span className={styles.dateHint}>{localTimeZoneLabel}</span>
        </div>
        <div className={styles.dateStrip}>
          <button
            className={styles.dateArrow}
            type="button"
            aria-label="Previous date"
            disabled={minimumDateKey !== undefined && selectedDate <= minimumDateKey}
            onClick={() => setRequestedDate(moveDate(selectedDate, -1))}
          >
            <ArrowBackIosNewRounded aria-hidden="true" />
          </button>
          <div className={styles.dateOptions}>
            {dates.map((date) => (
              <button
                className={`${styles.dateOption} ${selectedDate === date.value ? styles.dateOptionActive : ""}`}
                key={date.value}
                type="button"
                aria-pressed={selectedDate === date.value}
                onClick={() => setRequestedDate(date.value)}
              >
                <span>{date.weekday}</span>
                <strong>{date.day}</strong>
              </button>
            ))}
            <span
              className={styles.dateUnderline}
              style={{ left: `${10 + activeDateIndex * 20}%` }}
              aria-hidden="true"
            />
          </div>
          <button
            className={styles.dateArrow}
            type="button"
            aria-label="Next date"
            onClick={() => setRequestedDate(moveDate(selectedDate, 1))}
          >
            <ArrowForwardIosRounded aria-hidden="true" />
          </button>
        </div>
      </section>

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
        <section className={styles.gameList} aria-label="Games for selected date">
          {gamesResource.error ? (
            <div className={styles.emptyState} role="alert">
              <h2>Games could not be loaded</h2>
              <p>{gamesResource.error}</p>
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
                  : `No ${selectedFilter === "all" ? "games" : `${selectedFilter} games`} on this date`}
              </h2>
              <p>
                {!gamesResource.data?.data.length
                  ? "Games will appear here when they become available."
                  : "Choose another day to browse the fixture list."}
              </p>
            </div>
          )}
        </section>

        <aside className={styles.rail} aria-label="League overview">
          <section className={styles.railPanel}>
            <div className={styles.panelHeading}>
              <div>
                <p className={styles.panelEyebrow}>Next on court</p>
                <h2>Upcoming</h2>
              </div>
              <Link href="/schedule" aria-label="View full schedule">
                <ArrowForwardRounded aria-hidden="true" />
              </Link>
            </div>
            <div className={styles.upcomingList}>
              {upcomingResource.error ? (
                <p className={styles.railEmpty} role="alert">{upcomingResource.error}</p>
              ) : upcomingResource.isLoading ? (
                <SectionSkeleton rows={3} compact />
              ) : nextGames.length > 0 ? (
                nextGames.map((game) => {
                  const home = game.homeTeam;
                  const away = game.awayTeam;
                  if (!home || !away) return null;
                  return (
                    <div className={styles.upcomingItem} key={game.id}>
                      <span className={styles.upcomingTime}>{game.tipoff}</span>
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
                  Upcoming games will appear here when available.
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
