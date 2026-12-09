import Link from "next/link";

import type { Game } from "@/lib/basketball-data";
import { TeamMark } from "./team-mark";

import styles from "./game-card.module.css";

function statusLabel(game: Game) {
  if (game.status === "live") {
    return `Q${game.period} · ${game.clock}`;
  }
  return game.tipoff;
}

export function GameCard({
  game,
}: {
  game: Game;
}) {
  const home = game.homeTeam;
  const away = game.awayTeam;

  if (!home || !away) {
    return null;
  }

  const detailHref = `/matches/${game.id}`;
  const content = (
    <>
      <div className={styles.meta}>
        <span
          className={`${styles.status} ${game.status === "live" ? styles.statusLive : ""}`}
        >
          {game.status === "live" && <span className={styles.liveDot} aria-hidden="true" />}
          {game.status === "live" ? "Live" : game.status === "final" ? "Final" : "Upcoming"}
        </span>
        <span className={styles.time}>{statusLabel(game)}</span>
      </div>

      <div className={styles.matchup}>
        <div className={styles.teams}>
          {[
            { team: away, score: game.awayScore },
            { team: home, score: game.homeScore },
          ].map(({ team, score }) => {
            return (
              <div className={styles.teamRow} key={team.id}>
                <TeamMark teamId={team.id} size={27} />
                <span className={styles.teamName}>{team.name}</span>
                <span className={`${styles.score} ${game.status === "live" ? styles.scoreLive : ""}`}>
                  {score ?? "—"}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      <div className={styles.footer}>
        <span>{game.venue}</span>
      </div>
    </>
  );

  return (
    <Link
      className={`${styles.card} ${styles.cardLink}`}
      href={detailHref}
      aria-label={`Open ${away.name} at ${home.name} match details`}
    >
      {content}
    </Link>
  );
}
