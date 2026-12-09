"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import gsap from "gsap";

import { PageHeading } from "@/components/page-heading";
import { TeamMark } from "@/components/team-mark";
import { teams, type Conference } from "@/lib/preview-data";

import styles from "./standings-screen.module.css";

const conferences: Array<{ id: Conference; label: string }> = [
  { id: "east", label: "Eastern" },
  { id: "west", label: "Western" },
];

export function StandingsScreen() {
  const [conference, setConference] = useState<Conference>("east");
  const tableBodyRef = useRef<HTMLTableSectionElement>(null);
  const hasMounted = useRef(false);
  const rows = useMemo(
    () =>
      teams
        .filter((team) => team.conference === conference)
        .sort(
          (a, b) =>
            b.wins - a.wins ||
            (b.pointsFor - b.pointsAgainst) - (a.pointsFor - a.pointsAgainst),
        ),
    [conference],
  );

  useEffect(() => {
    if (!hasMounted.current) {
      hasMounted.current = true;
      return;
    }

    const tableBody = tableBodyRef.current;
    if (!tableBody) return;

    const motion = gsap.matchMedia();
    motion.add("(prefers-reduced-motion: no-preference)", () => {
      gsap.fromTo(
        tableBody.querySelectorAll("tr"),
        { clipPath: "inset(0 100% 0 0)", opacity: 0.72 },
        {
          clipPath: "inset(0 0 0 0)",
          opacity: 1,
          duration: 0.36,
          stagger: 0.022,
          ease: "power2.out",
          clearProps: "clipPath,opacity",
        },
      );
    });

    return () => motion.revert();
  }, [conference, rows]);

  return (
    <>
      <PageHeading
        title="Standings"
      />
      <div className={styles.toolbar}>
        <div className={styles.conferenceTabs} role="group" aria-label="Select conference">
          {conferences.map((item) => (
            <button
              className={`${styles.conferenceTab} ${conference === item.id ? styles.conferenceTabActive : ""}`}
              key={item.id}
              type="button"
              aria-pressed={conference === item.id}
              onClick={() => setConference(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <span className={styles.teamCount}>{rows.length} teams</span>
      </div>

      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <caption className={styles.visuallyHidden}>
            {conference === "east" ? "Eastern" : "Western"} Conference standings sample
          </caption>
          <colgroup>
            <col className={styles.rankColumn} />
            <col className={styles.teamColumn} />
            <col className={styles.statColumn} />
            <col className={styles.statColumn} />
            <col className={styles.statColumn} />
            <col className={`${styles.statColumn} ${styles.optionalColumn}`} />
            <col className={`${styles.statColumn} ${styles.optionalColumn}`} />
            <col className={styles.diffColumn} />
            <col className={`${styles.divisionColumn} ${styles.divisionColumnWidth}`} />
          </colgroup>
          <thead>
            <tr>
              <th className={styles.rankHeader} scope="col">#</th>
              <th className={styles.teamHeader} scope="col">Team</th>
              <th scope="col">GP</th>
              <th scope="col">W</th>
              <th scope="col">L</th>
              <th className={styles.optionalColumn} scope="col">PF</th>
              <th className={styles.optionalColumn} scope="col">PA</th>
              <th scope="col">DIFF</th>
              <th className={styles.divisionColumn} scope="col">Division</th>
            </tr>
          </thead>
          <tbody ref={tableBodyRef}>
            {rows.map((team, index) => {
              const differential = team.pointsFor - team.pointsAgainst;
              return (
                <tr key={team.id}>
                  <td className={`${styles.rankCell} ${index < 6 ? styles.playoffRank : ""}`}>
                    {index + 1}
                  </td>
                  <th className={styles.teamCell} scope="row">
                    <span className={styles.teamCellContent}>
                      <TeamMark teamId={team.id} size={27} />
                      <strong>{team.name}</strong>
                    </span>
                  </th>
                  <td>{team.wins + team.losses}</td>
                  <td className={styles.wins}>{team.wins}</td>
                  <td>{team.losses}</td>
                  <td className={styles.optionalColumn}>{team.pointsFor}</td>
                  <td className={styles.optionalColumn}>{team.pointsAgainst}</td>
                  <td className={differential >= 0 ? styles.positiveDiff : styles.negativeDiff}>
                    {differential > 0 ? "+" : ""}{differential}
                  </td>
                  <td className={styles.divisionColumn}>{team.division}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className={styles.tableNote}>
        <span className={styles.playoffKey} aria-hidden="true" />
        Top six positions highlighted
      </div>
    </>
  );
}
