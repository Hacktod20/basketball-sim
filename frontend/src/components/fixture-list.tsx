import Link from "next/link";

import { getLiveMinute, getLivePeriodLabel } from "@/lib/game-clock";
import { getTeam, matchDetails, type PreviewGame, type Team } from "@/lib/preview-data";
import { TeamMark } from "./team-mark";

import styles from "./fixture-list.module.css";

interface TeamResult {
  team: Team;
  score: number | undefined;
  side: "home" | "away";
}

function FixtureRow({
  game,
  showDateInsteadOfFinished,
}: {
  game: PreviewGame;
  showDateInsteadOfFinished: boolean;
}) {
  const home = getTeam(game.homeTeamId);
  const away = getTeam(game.awayTeamId);

  if (!home || !away) return null;

  const teamResults: TeamResult[] = [
    { team: away, score: game.awayScore, side: "away" as const },
    { team: home, score: game.homeScore, side: "home" as const },
  ].sort((first, second) => (second.score ?? -1) - (first.score ?? -1));
  const statusLabel =
    game.status === "final" && showDateInsteadOfFinished
      ? game.dateLabel
      : game.status === "final"
        ? "Finished"
        : game.status === "live"
          ? "Live"
          : "Scheduled";
  const liveMinute = game.status === "live" ? getLiveMinute(game) : undefined;

  const content = (
    <>
      <div className={styles.gameStatus}>
        <span className={`${styles.status} ${game.status === "live" ? styles.statusLive : ""}`}>
          {statusLabel}
        </span>
        {game.status === "live" && game.period && game.clock && (
          <span className={styles.statusMeta}>
            {getLivePeriodLabel(game.period)}
            {liveMinute !== undefined && (
              <>
                {" · "}
                <span className={styles.liveMinute} aria-label={`Minute ${liveMinute} of the quarter`}>
                  {liveMinute}&apos;
                </span>
              </>
            )}
          </span>
        )}
        {game.status === "scheduled" && (
          <span className={styles.statusMeta}>{game.tipoff}</span>
        )}
      </div>
      <div className={styles.teamRows}>
        {teamResults.map(({ team, score, side }) => (
          <div
            className={`${styles.teamRow} ${game.status === "scheduled" ? styles.teamRowScheduled : ""}`}
            key={team.id}
          >
            <TeamMark teamId={team.id} size={20} />
            <span className={styles.teamName}>{team.name}</span>
            {game.status !== "scheduled" && (
              <>
                <span
                  className={styles.finalScore}
                  aria-label={`${game.status === "final" ? "Final" : "Current"} score: ${score ?? "not available"}`}
                >
                  {score ?? "—"}
                </span>
                {[1, 2, 3, 4].map((period) => {
                  const points = game.periods?.find((entry) => entry.period === period)?.[side];
                  return (
                    <span
                      className={styles.periodScore}
                      key={period}
                      aria-label={`Q${period}: ${points ?? "not available"}`}
                    >
                      {points ?? "—"}
                    </span>
                  );
                })}
              </>
            )}
          </div>
        ))}
      </div>
    </>
  );

  if (matchDetails[game.id]) {
    return (
      <Link className={`${styles.resultGame} ${styles.resultGameLink}`} href={`/matches/${game.id}`}>
        {content}
      </Link>
    );
  }

  return <article className={styles.resultGame}>{content}</article>;
}

export function FixtureList({
  games,
  emptyTitle,
  emptyMessage = "Try another date or filter.",
  groupByDate = true,
  showDateInsteadOfFinished = false,
}: {
  games: PreviewGame[];
  emptyTitle: string;
  emptyMessage?: string;
  groupByDate?: boolean;
  showDateInsteadOfFinished?: boolean;
}) {
  if (games.length === 0) {
    return (
      <div className={styles.emptyState}>
        <h2>{emptyTitle}</h2>
        <p>{emptyMessage}</p>
      </div>
    );
  }

  const grouped = games.reduce<Record<string, PreviewGame[]>>((groups, game) => {
    groups[game.date] = [...(groups[game.date] ?? []), game];
    return groups;
  }, {});

  if (!groupByDate) {
    return (
      <div className={styles.list}>
        {games.map((game) => (
          <FixtureRow
            game={game}
            key={game.id}
            showDateInsteadOfFinished={showDateInsteadOfFinished}
          />
        ))}
      </div>
    );
  }

  return (
    <div className={styles.groups}>
      {Object.entries(grouped).map(([date, dateGames]) => (
        <section className={styles.group} key={date} aria-label={dateGames[0]?.dateLabel}>
          <h2 className={styles.groupHeading}>{dateGames[0]?.dateLabel}</h2>
          <div className={styles.list}>
            {dateGames.map((game) => (
              <FixtureRow
                game={game}
                key={game.id}
                showDateInsteadOfFinished={showDateInsteadOfFinished}
              />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
