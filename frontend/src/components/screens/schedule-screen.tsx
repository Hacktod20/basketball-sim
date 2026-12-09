"use client";

import { useMemo, useState } from "react";

import { FixtureList } from "@/components/fixture-list";
import { ScheduleToolbar, type ScheduleFilter } from "@/components/schedule-toolbar";
import { games, type GameStatus } from "@/lib/preview-data";

import styles from "@/components/fixture-list-layout.module.css";

const statusForFilter: Record<Exclude<ScheduleFilter, "All">, GameStatus> = {
  Live: "live",
  Finished: "final",
  Scheduled: "scheduled",
};

function toDateKey(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function ScheduleScreen() {
  const [activeFilter, setActiveFilter] = useState<ScheduleFilter>("All");
  const [selectedDate, setSelectedDate] = useState(() => new Date(2026, 11, 8));
  const selectedDateKey = toDateKey(selectedDate);

  const visibleGames = useMemo(
    () =>
      games.filter(
        (game) =>
          game.date === selectedDateKey &&
          (activeFilter === "All" || game.status === statusForFilter[activeFilter]),
      ),
    [activeFilter, selectedDateKey],
  );

  return (
    <section className={styles.fixtureSurface} aria-label="Schedule">
      <ScheduleToolbar
        activeFilter={activeFilter}
        selectedDate={selectedDate}
        onFilterChange={setActiveFilter}
        onDateChange={setSelectedDate}
      />
      <div className={styles.fixtureList}>
        <FixtureList
          games={visibleGames}
          emptyTitle="No games for this date"
          groupByDate={false}
        />
      </div>
    </section>
  );
}
