"use client";

import { useState } from "react";

import { FixtureList } from "@/components/fixture-list";
import { PageHeading } from "@/components/page-heading";
import { RoundSelector } from "@/components/round-selector";
import { ScreenSkeleton } from "@/components/screen-skeleton";
import { useApiResource, type ApiPage } from "@/lib/api-client";
import {
  mapApiFixture,
  type ApiFixtureDto,
  type ApiWorldDto,
} from "@/lib/basketball-data";

import layoutStyles from "@/components/fixture-list-layout.module.css";

export function ResultsScreen() {
  const [requestedRound, setRequestedRound] = useState<number | null>(null);
  const worldResource = useApiResource<ApiWorldDto>("/world", 3000);
  const roundCount = Math.max(1, worldResource.data?.round_count ?? 1);
  const selectedRound =
    requestedRound ??
    worldResource.data?.last_completed_round_number ??
    worldResource.data?.current_round?.round_number ??
    1;
  const fixturesPath = worldResource.data?.current_season_id
    ? `/fixtures?status=finished&season_id=${encodeURIComponent(worldResource.data.current_season_id)}&round_number=${selectedRound}&limit=100`
    : null;
  const resource = useApiResource<ApiPage<ApiFixtureDto>>(fixturesPath, 3000);
  const completedGames =
    resource.data?.data.map((fixture) => mapApiFixture(fixture)) ?? [];

  if (worldResource.isLoading || resource.isLoading) {
    return <ScreenSkeleton variant="results" />;
  }

  return (
    <>
      <PageHeading title="Results" />
      <RoundSelector
        round={selectedRound}
        roundCount={roundCount}
        onRoundChange={setRequestedRound}
      />
      {worldResource.error && (
        <p role="alert">
          World status unavailable: {worldResource.error}
        </p>
      )}
      {!worldResource.data?.current_season_id && !worldResource.error && (
        <p role="status">
          Results will appear when the world has an active season.
        </p>
      )}
      <section
        className={layoutStyles.fixtureSurface}
        aria-label={`Results for round ${selectedRound}`}
      >
        <div className={layoutStyles.fixtureList}>
          <FixtureList
            games={completedGames}
            emptyTitle={
              resource.error
                ? "Results could not be loaded"
                : "No completed games in this round"
            }
            emptyMessage={
              resource.error
                ? resource.error
                : "Completed results for this round will appear here when available."
            }
            groupByDate={false}
          />
        </div>
      </section>
    </>
  );
}
