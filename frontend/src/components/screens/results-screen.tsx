"use client";

import { useMemo, useState } from "react";

import { DateSelector } from "@/components/date-selector";
import { FixtureList } from "@/components/fixture-list";
import { PageHeading } from "@/components/page-heading";
import { games } from "@/lib/preview-data";

import layoutStyles from "@/components/fixture-list-layout.module.css";
import styles from "./results-screen.module.css";

const completedGames = games
  .filter((game) => game.status === "final");

function toDateKey(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function getLatestResultsDate() {
  const latestDate = completedGames.reduce<string | undefined>(
    (latest, game) => (latest === undefined || game.date > latest ? game.date : latest),
    undefined,
  );
  const [year, month, day] = (latestDate ?? "2026-12-08").split("-").map(Number);

  return new Date(year, month - 1, day);
}

export function ResultsScreen() {
  const [selectedDate, setSelectedDate] = useState(getLatestResultsDate);
  const selectedDateKey = toDateKey(selectedDate);
  const visibleGames = useMemo(
    () => completedGames.filter((game) => game.date === selectedDateKey),
    [selectedDateKey],
  );
  const selectedDateLabel = selectedDate.toLocaleDateString("en", {
    weekday: "long",
    month: "long",
    day: "numeric",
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
            emptyTitle="No completed games"
            emptyMessage="There are no completed games for this date."
            groupByDate={false}
            showDateInsteadOfFinished
          />
        </div>
      </section>
    </>
  );
}
