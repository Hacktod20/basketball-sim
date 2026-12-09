"use client";

import { DateSelector } from "./date-selector";
import styles from "./schedule-toolbar.module.css";

const filters = ["All", "Live", "Finished", "Scheduled"] as const;
export type ScheduleFilter = (typeof filters)[number];

export function ScheduleToolbar({
  activeFilter,
  selectedDate,
  timeZone,
  minimumDate,
  onFilterChange,
  onDateChange,
}: {
  activeFilter: ScheduleFilter;
  selectedDate: Date;
  timeZone: string;
  minimumDate?: Date;
  onFilterChange: (filter: ScheduleFilter) => void;
  onDateChange: (date: Date) => void;
}) {
  return (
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
      <DateSelector
        className={styles.dateSelector}
        selectedDate={selectedDate}
        timeZone={timeZone}
        minimumDate={minimumDate}
        onDateChange={onDateChange}
      />
    </div>
  );
}
