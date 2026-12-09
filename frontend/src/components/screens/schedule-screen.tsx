"use client";

import { useMemo, useState } from "react";

import { FixtureList } from "@/components/fixture-list";
import { ScreenSkeleton } from "@/components/screen-skeleton";
import { ScheduleToolbar, type ScheduleFilter } from "@/components/schedule-toolbar";
import { useApiResource, type ApiPage } from "@/lib/api-client";
import {
  dateFromDateKey,
  dateKeyInTimeZone,
  earliestSeasonDate,
  mapApiFixture,
  type ApiFixtureDto,
  type ApiSeasonDto,
  type GameStatus,
} from "@/lib/basketball-data";
import { useUserTimeZone } from "@/lib/use-user-time-zone";

import styles from "@/components/fixture-list-layout.module.css";

const statusForFilter: Record<Exclude<ScheduleFilter, "All">, GameStatus> = {
  Live: "live",
  Finished: "final",
  Scheduled: "scheduled",
};

export function ScheduleScreen() {
  const timeZone = useUserTimeZone();
  const [activeFilter, setActiveFilter] = useState<ScheduleFilter>("All");
  const [selectedDate, setSelectedDate] = useState(() => new Date());
  const seasonsResource = useApiResource<ApiPage<ApiSeasonDto>>("/seasons");
  const minimumDate = useMemo(
    () => earliestSeasonDate(seasonsResource.data?.data ?? [], timeZone),
    [seasonsResource.data, timeZone],
  );
  const minimumDateKey = minimumDate
    ? dateKeyInTimeZone(minimumDate, timeZone)
    : undefined;
  const requestedDateKey = dateKeyInTimeZone(selectedDate, timeZone);
  const selectedDateKey =
    minimumDateKey && requestedDateKey < minimumDateKey
      ? minimumDateKey
      : requestedDateKey;
  const displayedDate =
    selectedDateKey === requestedDateKey
      ? selectedDate
      : dateFromDateKey(selectedDateKey, timeZone);
  const resource = useApiResource<ApiPage<ApiFixtureDto>>(
    `/fixtures?date=${selectedDateKey}&timezone=${encodeURIComponent(timeZone)}&limit=100`,
  );
  const games = resource.data?.data.map((fixture) => mapApiFixture(fixture, timeZone)) ?? [];

  const visibleGames = games.filter(
    (game) =>
      game.date === selectedDateKey &&
      (activeFilter === "All" || game.status === statusForFilter[activeFilter]),
  );

  if (resource.isLoading) return <ScreenSkeleton variant="schedule" />;

  return (
    <section className={styles.fixtureSurface} aria-label="Schedule">
      <ScheduleToolbar
        activeFilter={activeFilter}
        selectedDate={displayedDate}
        timeZone={timeZone}
        minimumDate={minimumDate}
        onFilterChange={setActiveFilter}
        onDateChange={setSelectedDate}
      />
      {seasonsResource.error && (
        <p role="alert">
          Could not load the available date range: {seasonsResource.error}
        </p>
      )}
      <div className={styles.fixtureList}>
        <FixtureList
          games={visibleGames}
          emptyTitle={resource.error
            ? "Schedule could not be loaded"
            : games.length === 0
                ? "No games available yet"
                : "No games for this date"}
          emptyMessage={
            resource.error
              ? resource.error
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
