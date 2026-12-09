"use client";

import { useState } from "react";

import { FixtureList } from "@/components/fixture-list";
import { ScheduleToolbar, type ScheduleFilter } from "@/components/schedule-toolbar";
import { useApiResource, type ApiPage } from "@/lib/api-client";
import {
  mapApiFixture,
  type ApiFixtureDto,
  type GameStatus,
} from "@/lib/basketball-data";

import styles from "@/components/fixture-list-layout.module.css";

const statusForFilter: Record<Exclude<ScheduleFilter, "All">, GameStatus> = {
  Live: "live",
  Finished: "final",
  Scheduled: "scheduled",
};

function toDateKey(date: Date) {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(date);
  const value = (type: string) => parts.find((part) => part.type === type)?.value ?? "";
  return `${value("year")}-${value("month")}-${value("day")}`;
}

export function ScheduleScreen() {
  const [activeFilter, setActiveFilter] = useState<ScheduleFilter>("All");
  const [selectedDate, setSelectedDate] = useState(() => new Date());
  const selectedDateKey = toDateKey(selectedDate);
  const resource = useApiResource<ApiPage<ApiFixtureDto>>(
    `/fixtures?date=${selectedDateKey}&timezone=America%2FNew_York&limit=100`,
  );
  const games = resource.data?.data.map(mapApiFixture) ?? [];

  const visibleGames = games.filter(
    (game) =>
      game.date === selectedDateKey &&
      (activeFilter === "All" || game.status === statusForFilter[activeFilter]),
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
          emptyTitle={resource.error
            ? "Schedule could not be loaded"
            : resource.isLoading
              ? "Loading schedule"
              : games.length === 0
                ? "No games available yet"
                : "No games for this date"}
          emptyMessage={
            resource.error
              ? resource.error
              : resource.isLoading
                ? "Reading the current simulation schedule."
                : games.length === 0
              ? "Scheduled and live games will appear here when available."
              : "Try another date or filter."
          }
          groupByDate={false}
        />
      </div>
    </section>
  );
}
