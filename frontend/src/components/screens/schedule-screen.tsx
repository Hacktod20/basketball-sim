"use client";

import { useState } from "react";

import { FixtureList } from "@/components/fixture-list";
import { ScreenSkeleton } from "@/components/screen-skeleton";
import { ScheduleToolbar, type ScheduleFilter } from "@/components/schedule-toolbar";
import { useApiResource, type ApiPage } from "@/lib/api-client";
import {
  mapApiFixture,
  type ApiFixtureDto,
  type ApiWorldDto,
  type GameStatus,
} from "@/lib/basketball-data";

import styles from "@/components/fixture-list-layout.module.css";

const statusForFilter: Record<Exclude<ScheduleFilter, "All">, GameStatus> = {
  Live: "live",
  Finished: "final",
  Scheduled: "scheduled",
};

export function ScheduleScreen() {
  const [activeFilter, setActiveFilter] = useState<ScheduleFilter>("All");
  const [requestedRound, setRequestedRound] = useState<number | null>(null);
  const worldResource = useApiResource<ApiWorldDto>("/world", 15_000);
  const roundCount = Math.max(1, worldResource.data?.round_count ?? 1);
  const selectedRound =
    requestedRound ??
    worldResource.data?.current_round?.round_number ??
    worldResource.data?.last_completed_round_number ??
    1;
  const fixturesPath = worldResource.data?.current_season_id
    ? `/fixtures?season_id=${encodeURIComponent(worldResource.data.current_season_id)}&round_number=${selectedRound}&limit=100`
    : null;
  const resource = useApiResource<ApiPage<ApiFixtureDto>>(fixturesPath, 15_000);
  const games = resource.data?.data.map((fixture) => mapApiFixture(fixture)) ?? [];

  const visibleGames = games.filter(
    (game) => activeFilter === "All" || game.status === statusForFilter[activeFilter],
  );

  if (worldResource.isLoading || resource.isLoading) {
    return <ScreenSkeleton variant="schedule" />;
  }

  return (
    <section className={styles.fixtureSurface} aria-label="Schedule">
      <ScheduleToolbar
        activeFilter={activeFilter}
        selectedRound={selectedRound}
        roundCount={roundCount}
        onFilterChange={setActiveFilter}
        onRoundChange={setRequestedRound}
      />
      {worldResource.error && (
        <p role="alert">
          World status unavailable: {worldResource.error}
        </p>
      )}
      {!worldResource.data?.current_season_id && !worldResource.error && (
        <p role="status">
          Schedule will appear when the world has an active season.
        </p>
      )}
      <div className={styles.fixtureList}>
        <FixtureList
          games={visibleGames}
          emptyTitle={resource.error
            ? "Schedule could not be loaded"
            : games.length === 0 ? "No games available yet" : "No games in this round"}
          emptyMessage={
            resource.error
              ? resource.error
              : games.length === 0
              ? "Scheduled and live games will appear here when available."
              : "Choose another virtual round or filter."
          }
          groupByDate={false}
        />
      </div>
    </section>
  );
}
