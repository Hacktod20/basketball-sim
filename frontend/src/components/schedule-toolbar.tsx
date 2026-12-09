"use client";

import { RoundSelector } from "./round-selector";
import styles from "./schedule-toolbar.module.css";

const filters = ["All", "Live", "Finished", "Scheduled"] as const;
export type ScheduleFilter = (typeof filters)[number];

export function ScheduleToolbar({
  activeFilter,
  selectedRound,
  roundCount,
  onFilterChange,
  onRoundChange,
}: {
  activeFilter: ScheduleFilter;
  selectedRound: number;
  roundCount: number;
  onFilterChange: (filter: ScheduleFilter) => void;
  onRoundChange: (round: number) => void;
}) {
  return (
    <>
      <div className={styles.toolbar}>
        <div className={styles.filters} role="group" aria-label="Filter schedule">
          {filters.map((filter) => (
            <button
              key={filter}
              className={`${styles.filter} ${activeFilter === filter ? styles.filterActive : ""}`}
              type="button"
              aria-pressed={activeFilter === filter}
              onClick={() => onFilterChange(filter)}
            >
              {filter}
            </button>
          ))}
        </div>
      </div>
      <RoundSelector
        round={selectedRound}
        roundCount={roundCount}
        onRoundChange={onRoundChange}
      />
    </>
  );
}
