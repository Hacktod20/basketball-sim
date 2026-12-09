"use client";

import SearchRounded from "@mui/icons-material/SearchRounded";
import { useState } from "react";
import Link from "next/link";

import { PageHeading } from "@/components/page-heading";
import { TeamMark } from "@/components/team-mark";
import { useApiResource, type ApiPage } from "@/lib/api-client";
import {
  mapApiTeam,
  type ApiTeamDto,
  type Conference,
} from "@/lib/basketball-data";

import styles from "./teams-screen.module.css";

type ConferenceFilter = Conference | "all";

const filters: Array<{ value: ConferenceFilter; label: string }> = [
  { value: "all", label: "All teams" },
  { value: "east", label: "Eastern" },
  { value: "west", label: "Western" },
];

export function TeamsScreen() {
  const [conference, setConference] = useState<ConferenceFilter>("all");
  const [query, setQuery] = useState("");
  const resource = useApiResource<ApiPage<ApiTeamDto>>("/teams?limit=100");
  const teams = resource.data?.data.map(mapApiTeam) ?? [];
  const normalizedQuery = query.trim().toLowerCase();
  const visibleTeams = teams.filter(
    (team) =>
      (conference === "all" || team.conference === conference) &&
      (!normalizedQuery ||
        team.name.toLowerCase().includes(normalizedQuery) ||
        team.abbreviation.toLowerCase().includes(normalizedQuery)),
  );

  return (
    <>
      <PageHeading
        title="Teams"
      />
      <section className={styles.controls} aria-label="Filter teams">
        <div className={styles.searchBox}>
          <SearchRounded aria-hidden="true" />
          <label className={styles.visuallyHidden} htmlFor="team-search">Search teams</label>
          <input
            id="team-search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search teams"
          />
        </div>
        <div className={styles.filterGroup} role="group" aria-label="Conference">
          {filters.map((filter) => (
            <button
              className={`${styles.filter} ${conference === filter.value ? styles.filterActive : ""}`}
              key={filter.value}
              type="button"
              aria-pressed={conference === filter.value}
              onClick={() => setConference(filter.value)}
            >
              {filter.label}
            </button>
          ))}
        </div>
        <span className={styles.teamCount}>{visibleTeams.length} teams</span>
      </section>

      {resource.error ? (
        <div className={styles.emptyState} role="alert">
          <h2>Teams could not be loaded</h2>
          <p>{resource.error}</p>
        </div>
      ) : resource.isLoading ? (
        <div className={styles.emptyState} aria-live="polite">
          <h2>Loading teams</h2>
          <p>Reading current world rosters.</p>
        </div>
      ) : visibleTeams.length > 0 ? (
        <div className={styles.teamGrid}>
          {visibleTeams.map((team) => (
            <Link className={styles.teamCard} href={`/teams/${team.id}`} key={team.id}>
              <div className={styles.teamCardTop}>
                <span className={styles.teamLogo}>
                  <TeamMark teamId={team.id} size={38} />
                </span>
                <span className={styles.record}>
                  {team.wins ?? 0}–{team.losses ?? 0}
                </span>
              </div>
              <h2>{team.name}</h2>
              <p>
                {team.conference === "east" ? "Eastern" : "Western"} · {team.division}
              </p>
            </Link>
          ))}
        </div>
      ) : (
        <div className={styles.emptyState}>
          <h2>{teams.length === 0 ? "No teams available yet" : "No teams found"}</h2>
          <p>
            {teams.length === 0
              ? "Team information will appear here when it becomes available."
              : "Try another name or conference."}
          </p>
        </div>
      )}
    </>
  );
}
