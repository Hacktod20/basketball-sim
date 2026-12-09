"use client";

import { useMemo, useState } from "react";

import { DateSelector } from "@/components/date-selector";
import { FixtureList } from "@/components/fixture-list";
import { PageHeading } from "@/components/page-heading";
import { ScreenSkeleton } from "@/components/screen-skeleton";
import { useApiResource, type ApiPage } from "@/lib/api-client";
import {
  dateFromDateKey,
  dateKeyInTimeZone,
  earliestSeasonDate,
  mapApiFixture,
  type ApiFixtureDto,
  type ApiSeasonDto,
} from "@/lib/basketball-data";
import { useUserTimeZone } from "@/lib/use-user-time-zone";

import layoutStyles from "@/components/fixture-list-layout.module.css";
import styles from "./results-screen.module.css";

export function ResultsScreen() {
  const timeZone = useUserTimeZone();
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
    `/fixtures?status=finished&date=${selectedDateKey}&timezone=${encodeURIComponent(timeZone)}&limit=100`,
  );
  const completedGames =
    resource.data?.data.map((fixture) => mapApiFixture(fixture, timeZone)) ?? [];
  const visibleGames = completedGames.filter((game) => game.date === selectedDateKey);
  const selectedDateLabel = displayedDate.toLocaleDateString("en", {
    weekday: "long",
    month: "long",
    day: "numeric",
    timeZone,
  });

  if (resource.isLoading) return <ScreenSkeleton variant="results" />;

  return (
    <>
      <PageHeading title="Results" />
      <div className={styles.dateSelectorArea}>
        <DateSelector
          selectedDate={displayedDate}
          timeZone={timeZone}
          minimumDate={minimumDate}
          onDateChange={setSelectedDate}
          variant="wide"
        />
      </div>
      {seasonsResource.error && (
        <p role="alert">
          Could not load the available date range: {seasonsResource.error}
        </p>
      )}
      <section
        className={layoutStyles.fixtureSurface}
        aria-label={`Results for ${selectedDateLabel}`}
      >
        <div className={layoutStyles.fixtureList}>
          <FixtureList
            games={visibleGames}
            emptyTitle={
              resource.error
                ? "Results could not be loaded"
                : completedGames.length === 0
                ? "No results available yet"
                : "No completed games for this date"
            }
            emptyMessage={
              resource.error
                ? resource.error
                : completedGames.length === 0
                ? "Completed game results will appear here when available."
                : "Choose another date to browse completed games."
            }
            groupByDate={false}
            showDateInsteadOfFinished
          />
        </div>
      </section>
    </>
  );
}
