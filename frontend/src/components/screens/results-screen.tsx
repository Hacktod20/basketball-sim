"use client";

import { useState } from "react";

import { DateSelector } from "@/components/date-selector";
import { FixtureList } from "@/components/fixture-list";
import { PageHeading } from "@/components/page-heading";
import { useApiResource, type ApiPage } from "@/lib/api-client";
import {
  mapApiFixture,
  type ApiFixtureDto,
} from "@/lib/basketball-data";

import layoutStyles from "@/components/fixture-list-layout.module.css";
import styles from "./results-screen.module.css";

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

export function ResultsScreen() {
  const [selectedDate, setSelectedDate] = useState(() => new Date());
  const selectedDateKey = toDateKey(selectedDate);
  const resource = useApiResource<ApiPage<ApiFixtureDto>>(
    `/fixtures?status=finished&date=${selectedDateKey}&timezone=America%2FNew_York&limit=100`,
  );
  const completedGames = resource.data?.data.map(mapApiFixture) ?? [];
  const visibleGames = completedGames.filter((game) => game.date === selectedDateKey);
  const selectedDateLabel = selectedDate.toLocaleDateString("en", {
    weekday: "long",
    month: "long",
    day: "numeric",
    timeZone: "America/New_York",
  });

  return (
    <>
      <PageHeading title="Results" />
      <div className={styles.dateSelectorArea}>
        <DateSelector
          selectedDate={selectedDate}
          onDateChange={setSelectedDate}
          variant="wide"
        />
      </div>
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
                : resource.isLoading
                  ? "Loading results"
                  : completedGames.length === 0
                ? "No results available yet"
                : "No completed games for this date"
            }
            emptyMessage={
              resource.error
                ? resource.error
                : resource.isLoading
                  ? "Reading completed results from the simulation world."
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
