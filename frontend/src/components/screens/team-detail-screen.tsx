"use client";

import Link from "next/link";

import { PageHeading } from "@/components/page-heading";
import { ScreenSkeleton } from "@/components/screen-skeleton";
import { TeamMark } from "@/components/team-mark";
import { useApiResource } from "@/lib/api-client";

import styles from "./profile-screen.module.css";

interface TeamProfile {
  team: {
    id: string;
    name: string;
    abbreviation: string;
    conference: string;
    division: string;
    venue: { name: string | null; timezone: string };
    logo_path: string | null;
  };
  season_id: string | null;
  season_statistics: {
    wins: number;
    losses: number;
    points_for: number;
    points_against: number;
  } | null;
  roster: Array<{
    id: string;
    name: string;
    position: string | null;
    starter: boolean;
    availability: string;
    simulation_attributes: Record<string, number>;
  }>;
  recent_results: Array<{
    fixture_id: string;
    tipoff_at: string;
    home_team: { id: string; name: string };
    away_team: { id: string; name: string };
    home_points: number;
    away_points: number;
    status: string;
    finished_at: string | null;
  }>;
  season_game_count: number;
}

export function TeamDetailScreen({ teamId }: { teamId: string }) {
  const resource = useApiResource<TeamProfile>(
    `/teams/${encodeURIComponent(teamId)}`,
  );
  const profile = resource.data;

  if (resource.error) {
    return (
      <section className={styles.profileSurface} role="alert">
        <h1>Team profile unavailable</h1>
        <p>{resource.error}</p>
        <Link href="/teams">Back to teams</Link>
      </section>
    );
  }
  if (resource.isLoading) return <ScreenSkeleton variant="profile" />;
  if (!profile) {
    return (
      <section className={styles.profileSurface} aria-live="polite">
        <h1>Team not found</h1>
        <p>This team profile is unavailable.</p>
      </section>
    );
  }
  const { team, season_statistics: stats } = profile;
  const differential = stats ? stats.points_for - stats.points_against : null;

  return (
    <>
      <PageHeading title={team.name} />
      <section className={styles.profileSurface}>
        <header className={styles.profileHeader}>
          <TeamMark teamId={team.id} size={60} />
          <div>
            <h1>{team.name}</h1>
            <p>{team.conference} · {team.division} · {team.abbreviation}</p>
            <p>
              Venue name not recorded
              {team.venue.timezone ? ` · ${team.venue.timezone}` : ""}
            </p>
          </div>
        </header>

        <section className={styles.section} aria-labelledby="team-season-title">
          <div className={styles.sectionHeading}>
            <h2 id="team-season-title">Season record</h2>
            <span>{profile.season_id ?? "No season data"}</span>
          </div>
          {stats ? (
            <dl className={styles.statGrid}>
              <div><dt>Record</dt><dd>{stats.wins}–{stats.losses}</dd></div>
              <div><dt>Games played</dt><dd>{profile.season_game_count}</dd></div>
              <div><dt>Points for</dt><dd>{stats.points_for}</dd></div>
              <div><dt>Points against</dt><dd>{stats.points_against}</dd></div>
              <div><dt>Point differential</dt><dd>{differential}</dd></div>
            </dl>
          ) : (
            <p className={styles.muted}>No season standings are recorded yet.</p>
          )}
        </section>

        <section className={styles.section} aria-labelledby="team-roster-title">
          <div className={styles.sectionHeading}>
            <h2 id="team-roster-title">Current roster</h2>
            <span>{profile.roster.length} players</span>
          </div>
          {profile.roster.length ? (
            <div className={styles.tableScroll}>
              <table className={styles.dataTable}>
                <thead>
                  <tr><th scope="col">Player</th><th scope="col">Position</th><th scope="col">Status</th></tr>
                </thead>
                <tbody>
                  {profile.roster.map((player) => (
                    <tr key={player.id}>
                      <th scope="row">
                        <Link href={`/players/${player.id}`}>{player.name}</Link>
                        {player.starter && <small>Starter</small>}
                      </th>
                      <td>{player.position ?? "Not recorded"}</td>
                      <td>{player.availability}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className={styles.muted}>No roster is recorded for this season.</p>
          )}
        </section>

        <section className={styles.section} aria-labelledby="team-results-title">
          <div className={styles.sectionHeading}>
            <h2 id="team-results-title">Recent results</h2>
            <Link href="/results">All results</Link>
          </div>
          {profile.recent_results.length ? (
            <ul className={styles.resultList}>
              {profile.recent_results.map((result) => (
                <li key={result.fixture_id}>
                  <Link href={`/matches/${result.fixture_id}`}>
                    <span>{result.away_team.name} {result.away_points}</span>
                    <span>{result.home_team.name} {result.home_points}</span>
                    <time>{new Date(result.tipoff_at).toLocaleDateString()}</time>
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className={styles.muted}>No completed games are recorded for this season.</p>
          )}
        </section>
      </section>
    </>
  );
}
