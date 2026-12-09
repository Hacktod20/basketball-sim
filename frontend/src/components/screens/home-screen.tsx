"use client";

import ArrowBackIosNewRounded from "@mui/icons-material/ArrowBackIosNewRounded";
import ArrowForwardIosRounded from "@mui/icons-material/ArrowForwardIosRounded";
import ArrowForwardRounded from "@mui/icons-material/ArrowForwardRounded";
import Image from "next/image";
import Link from "next/link";
import { useMemo, useState } from "react";

import { GameCard } from "@/components/game-card";
import { PageHeading } from "@/components/page-heading";
import { TeamMark } from "@/components/team-mark";
import { games, getTeam, teams, type GameStatus } from "@/lib/preview-data";

import styles from "./home-screen.module.css";

const dates = [
  { value: "2026-12-07", weekday: "MON", day: "07" },
  { value: "2026-12-08", weekday: "TUE", day: "08" },
  { value: "2026-12-09", weekday: "WED", day: "09" },
  { value: "2026-12-10", weekday: "THU", day: "10" },
  { value: "2026-12-11", weekday: "FRI", day: "11" },
];

const filters: Array<{ value: GameStatus | "all"; label: string }> = [
  { value: "all", label: "All games" },
  { value: "live", label: "Live" },
  { value: "scheduled", label: "Upcoming" },
  { value: "final", label: "Final" },
];

function dateLabel(dateValue: string) {
  const date = new Date(`${dateValue}T12:00:00`);
  return new Intl.DateTimeFormat("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
  }).format(date);
}

export function HomeScreen() {
  const [selectedDate, setSelectedDate] = useState("2026-12-08");
  const [selectedFilter, setSelectedFilter] = useState<GameStatus | "all">("all");
  const dayGames = useMemo(
    () => games.filter((game) => game.date === selectedDate),
    [selectedDate],
  );
  const filteredGames =
    selectedFilter === "all"
      ? dayGames
      : dayGames.filter((game) => game.status === selectedFilter);
  const activeDateIndex = dates.findIndex((date) => date.value === selectedDate);
  const nextGames = games
    .filter((game) => game.status === "scheduled")
    .slice(0, 3);
  const leaders = [...teams]
    .sort((a, b) => b.wins - a.wins || (b.pointsFor - b.pointsAgainst) - (a.pointsFor - a.pointsAgainst))
    .slice(0, 3);

  return (
    <>
      <PageHeading title="Games" />
      <section className={styles.datePanel} aria-label="Choose game date">
        <div className={styles.dateHeading}>
          <div className={styles.dateTitle}>
            <Image src="/icon/calender.png" alt="" width={17} height={17} />
            <span>{dateLabel(selectedDate)}</span>
          </div>
          <span className={styles.dateHint}>ET</span>
        </div>
        <div className={styles.dateStrip}>
          <button
            className={styles.dateArrow}
            type="button"
            aria-label="Previous date"
            disabled={activeDateIndex <= 0}
            onClick={() => setSelectedDate(dates[Math.max(activeDateIndex - 1, 0)].value)}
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
                onClick={() => setSelectedDate(date.value)}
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
            disabled={activeDateIndex >= dates.length - 1}
            onClick={() => setSelectedDate(dates[Math.min(activeDateIndex + 1, dates.length - 1)].value)}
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
          {filteredGames.length > 0 ? (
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
              <h2>No {selectedFilter === "all" ? "games" : `${selectedFilter} games`} on this date</h2>
              <p>Choose another day to browse the fixture list.</p>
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
              {nextGames.map((game) => {
                const home = getTeam(game.homeTeamId);
                const away = getTeam(game.awayTeamId);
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
              })}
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
            <div className={styles.leaderList}>
              {leaders.map((team, index) => (
                <div className={styles.leaderRow} key={team.id}>
                  <span className={styles.leaderRank}>{String(index + 1).padStart(2, "0")}</span>
                  <TeamMark teamId={team.id} size={25} />
                  <span className={styles.leaderName}>{team.abbreviation}</span>
                  <span className={styles.leaderRecord}>
                    {team.wins}–{team.losses}
                  </span>
                </div>
              ))}
            </div>
            <Link className={styles.tableLink} href="/standings">
              Full standings <ArrowForwardRounded aria-hidden="true" />
            </Link>
          </section>
        </aside>
      </div>
    </>
  );
}
