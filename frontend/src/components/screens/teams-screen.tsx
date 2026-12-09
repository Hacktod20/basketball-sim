"use client";

import SearchRounded from "@mui/icons-material/SearchRounded";
import { useMemo, useState } from "react";

import { PageHeading } from "@/components/page-heading";
import { TeamMark } from "@/components/team-mark";
import { teams, type Conference } from "@/lib/preview-data";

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
  const visibleTeams = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    return teams.filter(
      (team) =>
        (conference === "all" || team.conference === conference) &&
        (!normalizedQuery ||
          team.name.toLowerCase().includes(normalizedQuery) ||
          team.abbreviation.toLowerCase().includes(normalizedQuery)),
    );
  }, [conference, query]);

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

      {visibleTeams.length > 0 ? (
        <div className={styles.teamGrid}>
          {visibleTeams.map((team) => (
            <article className={styles.teamCard} key={team.id}>
              <div className={styles.teamCardTop}>
                <span className={styles.teamLogo}>
                  <TeamMark teamId={team.id} size={38} />
                </span>
                <span className={styles.record}>{team.wins}–{team.losses}</span>
              </div>
              <h2>{team.name}</h2>
              <p>{team.conference === "east" ? "Eastern" : "Western"} · {team.division}</p>
            </article>
          ))}
        </div>
      ) : (
        <div className={styles.emptyState}>
          <h2>No teams found</h2>
          <p>Try another name or conference.</p>
        </div>
      )}
    </>
  );
}
