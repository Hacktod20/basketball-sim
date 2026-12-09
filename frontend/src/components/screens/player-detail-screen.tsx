"use client";

import Link from "next/link";

import { PageHeading } from "@/components/page-heading";
import { useApiResource } from "@/lib/api-client";

import styles from "./profile-screen.module.css";

interface PlayerProfile {
  id: string;
  name: string;
  position: string | null;
  height_inches: number | null;
  weight_pounds: number | null;
  birth_date: string | null;
  country: string | null;
  team: { id: string; name: string } | null;
  availability: string | null;
  two_way: boolean | null;
  season_id: string | null;
  simulation_attributes: Record<string, number>;
  simulation_statistics: Record<string, number> | null;
  historical_source: string;
  statistics_source: string;
}

interface HistoricalSeason {
  season: number;
  season_type: string;
  team_id: string | null;
  games_played: number | null;
  minutes: number | null;
  statistics: Record<string, number>;
  source: string;
}

interface PlayerHistory {
  data: HistoricalSeason[];
  source: string;
  is_simulation_data: false;
}

interface PlayerGame {
  match_id: string;
  season_id: string;
  tipoff_at: string;
  home_team_id: string;
  away_team_id: string;
  home_points: number;
  away_points: number;
  points: number;
  rebounds: number;
  assists: number;
  minutes_seconds: number;
}

interface PlayerGames {
  data: PlayerGame[];
  statistics_source: string;
}

function formatHeight(inches: number | null) {
  if (inches === null) return "Not recorded";
  return `${Math.floor(inches / 12)}′${inches % 12}″`;
}

export function PlayerDetailScreen({ playerId }: { playerId: string }) {
  const path = `/players/${encodeURIComponent(playerId)}`;
  const profileResource = useApiResource<PlayerProfile>(path);
  const historyResource = useApiResource<PlayerHistory>(`${path}/history?limit=10`);
  const gamesResource = useApiResource<PlayerGames>(`${path}/games?limit=10`);
  const profile = profileResource.data;

  if (profileResource.error) {
    return (
      <section className={styles.profileSurface} role="alert">
        <h1>Player profile unavailable</h1>
        <p>{profileResource.error}</p>
        <Link href="/teams">Back to teams</Link>
      </section>
    );
  }
  if (!profile) {
    return (
      <section className={styles.profileSurface} aria-live="polite">
        <h1>{profileResource.isLoading ? "Loading player" : "Player not found"}</h1>
        <p>Reading player information from the simulation world.</p>
      </section>
    );
  }
  const stats = profile.simulation_statistics;

  return (
    <>
      <PageHeading title={profile.name} />
      <section className={styles.profileSurface}>
        <header className={styles.profileHeader}>
          <div className={styles.playerMark} aria-hidden="true">
            {(profile.position ?? "P").slice(0, 2).toUpperCase()}
          </div>
          <div>
            <h1>{profile.name}</h1>
            <p>{profile.position ?? "Position not recorded"} · {formatHeight(profile.height_inches)}</p>
            <p>
              {profile.team
                ? <Link href={`/teams/${profile.team.id}`}>{profile.team.name}</Link>
                : "No current simulation team"}
              {profile.availability ? ` · ${profile.availability}` : ""}
            </p>
          </div>
        </header>

        <section className={styles.section} aria-labelledby="player-season-title">
          <div className={styles.sectionHeading}>
            <h2 id="player-season-title">Simulation season statistics</h2>
            <span>{profile.season_id ?? "No active season"}</span>
          </div>
          {stats ? (
            <dl className={styles.statGrid}>
              {Object.entries(stats).map(([name, value]) => (
                <div key={name}>
                  <dt>{name.replaceAll("_", " ")}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className={styles.muted}>No simulation box scores are recorded yet.</p>
          )}
        </section>

        <section className={styles.section} aria-labelledby="player-games-title">
          <div className={styles.sectionHeading}>
            <h2 id="player-games-title">Recent simulation games</h2>
            <span>{gamesResource.data?.statistics_source ?? "simulation_world"}</span>
          </div>
          {gamesResource.error ? (
            <p className={styles.error} role="alert">{gamesResource.error}</p>
          ) : gamesResource.isLoading ? (
            <p className={styles.muted}>Loading game log.</p>
          ) : gamesResource.data?.data.length ? (
            <ul className={styles.resultList}>
              {gamesResource.data.data.map((game) => (
                <li key={game.match_id}>
                  <Link href={`/matches/${game.match_id}`}>
                    <span>{new Date(game.tipoff_at).toLocaleDateString()}</span>
                    <span>{game.points} PTS · {game.rebounds} REB · {game.assists} AST</span>
                    <span>{game.home_points}–{game.away_points}</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className={styles.muted}>No completed game log is available.</p>
          )}
        </section>

        <section className={styles.section} aria-labelledby="player-history-title">
          <div className={styles.sectionHeading}>
            <h2 id="player-history-title">Historical source records</h2>
            <span>Not current simulation statistics</span>
          </div>
          <p className={styles.muted}>{profile.historical_source}</p>
          {historyResource.error ? (
            <p className={styles.error} role="alert">{historyResource.error}</p>
          ) : historyResource.isLoading ? (
            <p className={styles.muted}>Loading historical reference data.</p>
          ) : historyResource.data?.data.length ? (
            <div className={styles.tableScroll}>
              <table className={styles.dataTable}>
                <thead>
                  <tr><th scope="col">Season</th><th scope="col">Type</th><th scope="col">GP</th><th scope="col">Source</th></tr>
                </thead>
                <tbody>
                  {historyResource.data.data.map((season) => (
                    <tr key={`${season.season}-${season.season_type}`}>
                      <th scope="row">{season.season}</th>
                      <td>{season.season_type}</td>
                      <td>{season.games_played ?? "—"}</td>
                      <td>{season.source}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className={styles.muted}>No historical season rows are available.</p>
          )}
        </section>
      </section>
    </>
  );
}
