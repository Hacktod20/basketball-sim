"use client";

import { useState } from "react";

import { TeamMark } from "@/components/team-mark";
import {
  getTeam,
  matchDetails,
  type PreviewGame,
  type Team,
} from "@/lib/preview-data";
import { getLiveMinute, getLivePeriodName } from "@/lib/game-clock";

import styles from "./match-detail-screen.module.css";

const detailTabsBySection = {
  Match: ["Summary", "Player stats", "Stats", "Match history"],
  H2H: ["Overall", "Home", "Away"],
} as const;
const mainTabs = ["Match", "H2H"] as const;
type MainTab = (typeof mainTabs)[number];
type DetailTab = (typeof detailTabsBySection)[MainTab][number];
type StatMetric = { label: string; awayValue?: number; homeValue?: number };
const statsPeriods = [
  { value: "match", label: "Match" },
  { value: 1, label: "1st Quarter" },
  { value: 2, label: "2nd Quarter" },
  { value: 3, label: "3rd Quarter" },
  { value: 4, label: "4th Quarter" },
] as const;
type StatsPeriod = (typeof statsPeriods)[number]["value"];

function formatGameDateTime(game: PreviewGame) {
  const [year, month, day] = game.date.split("-");
  const time = /^(\d{1,2}):(\d{2})\s*(AM|PM)$/i.exec(game.tipoff);

  if (!time || !year || !month || !day) return `${game.date} ${game.tipoff}`;

  const hour = (Number(time[1]) % 12) + (time[3].toUpperCase() === "PM" ? 12 : 0);
  return `${day}.${month}.${year} ${String(hour).padStart(2, "0")}:${time[2]}`;
}

function TeamBlock({ teamId }: { teamId: string }) {
  const team = getTeam(teamId);
  if (!team) return null;

  return (
    <div className={styles.teamBlock}>
      <span className={styles.teamLogo}>
        <TeamMark teamId={team.id} size={52} />
      </span>
      <span className={styles.teamName}>{team.name}</span>
    </div>
  );
}

function ScoreSummary({
  game,
  away,
  home,
}: {
  game: PreviewGame;
  away: Team;
  home: Team;
}) {
  const periods = game.periods?.length
    ? [...game.periods].sort((a, b) => a.period - b.period).map(({ period }) => period)
    : [1, 2, 3, 4];
  const awayLeads =
    game.awayScore !== undefined &&
    game.homeScore !== undefined &&
    game.awayScore > game.homeScore;
  const homeLeads =
    game.awayScore !== undefined &&
    game.homeScore !== undefined &&
    game.homeScore > game.awayScore;
  const rows = [
    { team: away, side: "away" as const, score: game.awayScore, winner: awayLeads },
    { team: home, side: "home" as const, score: game.homeScore, winner: homeLeads },
  ];

  return (
    <section
      className={`${styles.summaryScore} ${game.status === "live" ? styles.summaryScoreLive : ""}`}
      aria-labelledby="summary-score-title"
    >
      <h2
        className={styles.summaryScoreTitle}
        id="summary-score-title"
        aria-label={game.status === "live" ? "Score, live" : undefined}
      >
        Score
      </h2>
      <table className={styles.scoreTable}>
        <caption className={styles.visuallyHidden}>Team scores by period</caption>
        <colgroup>
          <col className={styles.scoreTeamColumn} />
        </colgroup>
        <thead className={styles.visuallyHidden}>
          <tr>
            <th scope="col">Team</th>
            <th scope="col">Total</th>
            {periods.map((period) => (
              <th key={period} scope="col">Period {period}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ team, side, score, winner }) => (
            <tr className={winner ? styles.winningScoreRow : ""} key={team.id}>
              <th scope="row">{team.name}</th>
              <td className={styles.totalScore}>{score ?? "—"}</td>
              {periods.map((period) => (
                <td key={period}>
                  {game.periods?.find((periodScore) => periodScore.period === period)?.[side] ?? "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function formatMeetingDate(dateValue: string) {
  const date = /^([A-Za-z]{3})\s+(\d{1,2}),\s+(\d{4})$/.exec(dateValue);
  const monthNumber: Record<string, string> = {
    Jan: "01",
    Feb: "02",
    Mar: "03",
    Apr: "04",
    May: "05",
    Jun: "06",
    Jul: "07",
    Aug: "08",
    Sep: "09",
    Oct: "10",
    Nov: "11",
    Dec: "12",
  };
  const month = date ? monthNumber[date[1]] : undefined;

  if (!date || !month) return dateValue;
  return `${date[2].padStart(2, "0")}.${month}.${date[3].slice(-2)}`;
}

function HeadToHeadMatches({
  meetings,
  activeFilter,
  currentHomeTeamId,
}: {
  meetings: NonNullable<(typeof matchDetails)[string]>["meetings"];
  activeFilter: "Overall" | "Home" | "Away";
  currentHomeTeamId: string;
}) {
  const filteredMeetings = meetings.filter((meeting) => {
    if (activeFilter === "Home") return meeting.homeTeamId === currentHomeTeamId;
    if (activeFilter === "Away") return meeting.awayTeamId === currentHomeTeamId;
    return true;
  });

  return (
    <section className={styles.h2hSection} aria-labelledby="h2h-title">
      <h2 className={styles.h2hTitle} id="h2h-title">Head-to-head matches</h2>
      {filteredMeetings.length > 0 ? (
        <ol className={styles.h2hList}>
          {filteredMeetings.map((meeting) => {
            const homeTeam = getTeam(meeting.homeTeamId);
            const awayTeam = getTeam(meeting.awayTeamId);
            if (!homeTeam || !awayTeam) return null;

            return (
              <li
                className={styles.h2hRow}
                key={`${meeting.date}-${meeting.homeTeamId}-${meeting.awayTeamId}`}
              >
                <time className={styles.h2hDate}>{formatMeetingDate(meeting.date)}</time>
                <div className={styles.h2hTeams}>
                  <span className={styles.h2hTeam}>
                    <TeamMark teamId={homeTeam.id} size={17} />
                    <span>{homeTeam.name}</span>
                  </span>
                  <span className={styles.h2hTeam}>
                    <TeamMark teamId={awayTeam.id} size={17} />
                    <span>{awayTeam.name}</span>
                  </span>
                </div>
                <div
                  className={styles.h2hScores}
                  aria-label={`${homeTeam.name} ${meeting.homeScore}, ${awayTeam.name} ${meeting.awayScore}`}
                >
                  <span aria-hidden="true">{meeting.homeScore}</span>
                  <span aria-hidden="true">{meeting.awayScore}</span>
                </div>
              </li>
            );
          })}
        </ol>
      ) : (
        <p className={styles.h2hEmpty}>No previous meetings for this venue filter.</p>
      )}
    </section>
  );
}

function StatComparisonRow({
  label,
  awayName,
  homeName,
  awayValue,
  homeValue,
}: {
  label: string;
  awayName: string;
  homeName: string;
  awayValue?: number;
  homeValue?: number;
}) {
  const hasBothValues = awayValue !== undefined && homeValue !== undefined;
  const total = hasBothValues ? awayValue + homeValue : 0;
  const awayWidth = total === 0 ? 50 : ((awayValue ?? 0) / total) * 100;
  const homeWidth = total === 0 ? 50 : ((homeValue ?? 0) / total) * 100;
  const awayLeads = hasBothValues && awayValue > homeValue;
  const homeLeads = hasBothValues && homeValue > awayValue;
  const formatValue = (value: number | undefined) => value ?? "—";

  return (
    <div
      className={styles.statComparison}
      role="group"
      aria-label={`${label}. ${awayName}: ${formatValue(awayValue)}. ${homeName}: ${formatValue(homeValue)}.`}
    >
      <div className={styles.statLabels} aria-hidden="true">
        <span className={styles.statValue}>{formatValue(awayValue)}</span>
        <span className={styles.statName}>{label}</span>
        <span className={styles.statValue}>{formatValue(homeValue)}</span>
      </div>
      <div className={styles.statBar} aria-hidden="true">
        {hasBothValues && (
          <>
            <span
              className={`${styles.statBarSide} ${awayLeads ? styles.statBarLeader : styles.statBarOther}`}
              style={{ width: `calc(${awayWidth}% - 1px)` }}
            />
            <span
              className={`${styles.statBarSide} ${homeLeads ? styles.statBarLeader : styles.statBarOther}`}
              style={{ width: `calc(${homeWidth}% - 1px)` }}
            />
          </>
        )}
      </div>
    </div>
  );
}

export function MatchDetailScreen({ game }: { game: PreviewGame }) {
  const [activeMainTab, setActiveMainTab] = useState<MainTab>("Match");
  const [activeDetailTab, setActiveDetailTab] = useState<DetailTab | "">("Summary");
  const [activeStatsPeriod, setActiveStatsPeriod] = useState<StatsPeriod>("match");
  const visibleDetailTabs = detailTabsBySection[activeMainTab];
  const away = getTeam(game.awayTeamId);
  const home = getTeam(game.homeTeamId);
  if (!away || !home) return null;
  const matchStats = matchDetails[game.id];
  const statGroups: { title: string; rows: StatMetric[] }[] = [
    {
      title: "Rebounds",
      rows: [
        { label: "Offensive rebounds" },
        { label: "Defensive rebounds" },
        {
          label: "Total rebounds",
          awayValue: matchStats?.awayStats.rebounds,
          homeValue: matchStats?.homeStats.rebounds,
        },
      ],
    },
    {
      title: "Other",
      rows: [
        {
          label: "Assists",
          awayValue: matchStats?.awayStats.assists,
          homeValue: matchStats?.homeStats.assists,
        },
        { label: "Blocks" },
        {
          label: "Turnovers",
          awayValue: matchStats?.awayStats.turnovers,
          homeValue: matchStats?.homeStats.turnovers,
        },
        { label: "Steals" },
        {
          label: "Personal fouls",
          awayValue: matchStats?.awayStats.fouls,
          homeValue: matchStats?.homeStats.fouls,
        },
      ],
    },
  ];

  const status = game.status === "final" ? "Finished" : "Scheduled";
  const liveMinute = game.status === "live" ? getLiveMinute(game) : undefined;

  return (
    <section className={styles.detailSurface} aria-label={`${away.name} vs ${home.name} match`}>
      <h1 className={styles.visuallyHidden}>{away.name} vs {home.name}</h1>
      <div className={styles.scoreboard}>
        <TeamBlock teamId={away.id} />
        <div className={styles.scoreCenter}>
          <span className={styles.gameDate}>{formatGameDateTime(game)}</span>
          <strong className={`${styles.score} ${game.status === "live" ? styles.liveScore : ""}`}>
            {game.awayScore ?? "—"} - {game.homeScore ?? "—"}
          </strong>
          <span
            className={`${styles.gameStatus} ${game.status === "live" ? styles.liveStatus : ""}`}
            aria-label={
              game.status === "live"
                ? `Live, ${getLivePeriodName(game.period)}${liveMinute ? `, minute ${liveMinute}` : ""}`
                : status
            }
          >
            {game.status === "live" ? (
              <>
                {getLivePeriodName(game.period)}
                {liveMinute && (
                  <>
                    {" - "}
                    <span className={styles.liveMinute} aria-label={`Minute ${liveMinute} of the quarter`}>
                      {liveMinute}&apos;
                    </span>
                  </>
                )}
              </>
            ) : (
              status
            )}
          </span>
        </div>
        <TeamBlock teamId={home.id} />
      </div>

      <nav className={styles.mainTabs} aria-label="Match sections">
        {mainTabs.map((tab) => (
          <button
            className={`${styles.mainTab} ${activeMainTab === tab ? styles.mainTabActive : ""}`}
            key={tab}
            type="button"
            aria-pressed={activeMainTab === tab}
            onClick={() => {
              setActiveMainTab(tab);
              setActiveDetailTab(detailTabsBySection[tab][0] ?? "");
            }}
          >
            {tab}
          </button>
        ))}
      </nav>

      {visibleDetailTabs.length > 0 && (
        <div
          className={styles.detailTabs}
          role="group"
          aria-label={activeMainTab === "H2H" ? "Head-to-head filters" : "Match details"}
        >
          {visibleDetailTabs.map((tab) => (
            <button
              className={`${styles.detailTab} ${activeDetailTab === tab ? styles.detailTabActive : ""}`}
              key={tab}
              type="button"
              aria-pressed={activeDetailTab === tab}
              onClick={() => setActiveDetailTab(tab)}
            >
              {tab}
            </button>
          ))}
        </div>
      )}

      {activeMainTab === "Match" && activeDetailTab === "Summary" && (
        <ScoreSummary game={game} away={away} home={home} />
      )}

      {activeMainTab === "Match" && activeDetailTab === "Stats" && (
        <section className={styles.statsPanel} aria-label="Team statistics">
          <div className={styles.statsPeriodTabs} role="group" aria-label="Statistics period">
            {statsPeriods.map((period) => (
              <button
                className={`${styles.statsPeriodTab} ${activeStatsPeriod === period.value ? styles.statsPeriodTabActive : ""}`}
                key={period.value}
                type="button"
                aria-pressed={activeStatsPeriod === period.value}
                onClick={() => setActiveStatsPeriod(period.value)}
              >
                {period.label}
              </button>
            ))}
          </div>

          {activeStatsPeriod === "match" ? (
            <div className={styles.statGroups}>
              {statGroups.map((group) => (
                <section className={styles.statGroup} key={group.title} aria-label={group.title}>
                  <h2 className={styles.statGroupTitle}>{group.title}</h2>
                  {group.rows.map((row) => (
                    <StatComparisonRow
                      awayName={away.name}
                      awayValue={row.awayValue}
                      homeName={home.name}
                      homeValue={row.homeValue}
                      key={row.label}
                      label={row.label}
                    />
                  ))}
                </section>
              ))}
            </div>
          ) : (
            <p className={styles.statsDataMessage}>
              Quarter-by-quarter team stats are not available in this preview yet.
            </p>
          )}
        </section>
      )}

      {activeMainTab === "H2H" && (
        <HeadToHeadMatches
          activeFilter={activeDetailTab === "Home" || activeDetailTab === "Away" ? activeDetailTab : "Overall"}
          currentHomeTeamId={game.homeTeamId}
          meetings={matchDetails[game.id]?.meetings ?? []}
        />
      )}
    </section>
  );
}
