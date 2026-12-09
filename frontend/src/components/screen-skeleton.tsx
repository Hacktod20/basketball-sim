import styles from "./screen-skeleton.module.css";

export type ScreenSkeletonVariant =
  | "games"
  | "schedule"
  | "results"
  | "standings"
  | "teams"
  | "match"
  | "profile";

const labels: Record<ScreenSkeletonVariant, string> = {
  games: "games",
  schedule: "schedule",
  results: "results",
  standings: "standings",
  teams: "teams",
  match: "match details",
  profile: "profile",
};

function Bar({ className = "" }: { className?: string }) {
  return <span className={`${styles.bar} ${className}`} />;
}

function FixtureCard() {
  return (
    <div className={styles.fixtureCard}>
      <Bar className={styles.fixtureMeta} />
      <div className={styles.fixtureTeams}>
        <div className={styles.fixtureTeam}>
          <Bar className={styles.teamMark} />
          <Bar className={styles.teamName} />
          <Bar className={styles.teamScore} />
        </div>
        <div className={styles.fixtureTeam}>
          <Bar className={styles.teamMark} />
          <Bar className={styles.teamName} />
          <Bar className={styles.teamScore} />
        </div>
      </div>
    </div>
  );
}

function StandingsSkeleton() {
  return (
    <>
      <div className={styles.controls}>
        <Bar className={styles.pill} />
        <Bar className={styles.pill} />
        <Bar className={styles.count} />
      </div>
      <div className={styles.table}>
        <div className={`${styles.tableRow} ${styles.tableHeader}`}>
          {Array.from({ length: 9 }, (_, index) => (
            <Bar className={index === 1 ? styles.tableTeam : styles.tableValue} key={index} />
          ))}
        </div>
        {Array.from({ length: 12 }, (_, row) => (
          <div className={styles.tableRow} key={row}>
            {Array.from({ length: 9 }, (_, column) => (
              <Bar
                className={column === 1 ? styles.tableTeam : styles.tableValue}
                key={column}
              />
            ))}
          </div>
        ))}
      </div>
    </>
  );
}

function TeamsSkeleton() {
  return (
    <>
      <div className={styles.controls}>
        <Bar className={styles.search} />
        <Bar className={styles.pill} />
        <Bar className={styles.pill} />
        <Bar className={styles.pill} />
      </div>
      <div className={styles.teamGrid}>
        {Array.from({ length: 12 }, (_, index) => (
          <div className={styles.teamCard} key={index}>
            <Bar className={styles.teamLogo} />
            <Bar className={styles.teamCardTitle} />
            <Bar className={styles.teamCardMeta} />
          </div>
        ))}
      </div>
    </>
  );
}

function MatchSkeleton() {
  return (
    <>
      <div className={styles.scoreboard}>
        <div className={styles.scoreTeam}>
          <Bar className={styles.largeTeamMark} />
          <Bar className={styles.scoreTeamName} />
        </div>
        <div className={styles.scoreCenter}>
          <Bar className={styles.score} />
          <Bar className={styles.matchMeta} />
        </div>
        <div className={styles.scoreTeam}>
          <Bar className={styles.largeTeamMark} />
          <Bar className={styles.scoreTeamName} />
        </div>
      </div>
      <div className={styles.matchTabs}>
        <Bar className={styles.pill} />
        <Bar className={styles.pill} />
      </div>
      <div className={styles.detailPanel}>
        <Bar className={styles.panelTitle} />
        {Array.from({ length: 4 }, (_, index) => (
          <Bar className={styles.detailRow} key={index} />
        ))}
      </div>
    </>
  );
}

function ProfileSkeleton() {
  return (
    <>
      <div className={styles.profileHeader}>
        <Bar className={styles.profileMark} />
        <div className={styles.profileMeta}>
          <Bar className={styles.profileTitle} />
          <Bar className={styles.profileMetaLine} />
        </div>
      </div>
      <div className={styles.detailPanel}>
        <Bar className={styles.panelTitle} />
        {Array.from({ length: 4 }, (_, index) => (
          <Bar className={styles.detailRow} key={index} />
        ))}
      </div>
      <div className={styles.detailPanel}>
        <Bar className={styles.panelTitle} />
        {Array.from({ length: 3 }, (_, index) => (
          <Bar className={styles.detailRow} key={index} />
        ))}
      </div>
    </>
  );
}

export function ScreenSkeleton({ variant }: { variant: ScreenSkeletonVariant }) {
  return (
    <div className={styles.page} role="status" aria-busy="true">
      <span className={styles.visuallyHidden}>Loading {labels[variant]}…</span>
      <div aria-hidden="true">
        <div className={styles.heading}>
          <Bar className={styles.title} />
          <Bar className={styles.headingAction} />
        </div>

        {variant === "standings" ? (
          <StandingsSkeleton />
        ) : variant === "teams" ? (
          <TeamsSkeleton />
        ) : variant === "match" ? (
          <MatchSkeleton />
        ) : variant === "profile" ? (
          <ProfileSkeleton />
        ) : (
          <>
            {variant === "games" ? (
              <>
                <div className={styles.datePanel}>
                  <div className={styles.dateHeading}>
                    <Bar className={styles.dateLabel} />
                    <Bar className={styles.dateHint} />
                  </div>
                  <div className={styles.dateStrip}>
                    <Bar className={styles.dateArrow} />
                    <div className={styles.datePicker}>
                      {Array.from({ length: 5 }, (_, index) => (
                        <Bar className={styles.date} key={index} />
                      ))}
                      <Bar className={styles.dateUnderline} />
                    </div>
                    <Bar className={styles.dateArrow} />
                  </div>
                </div>
                <div className={styles.filters}>
                  {Array.from({ length: 4 }, (_, index) => (
                    <Bar className={styles.pill} key={index} />
                  ))}
                </div>
              </>
            ) : (
              <div className={styles.controls}>
                {variant === "schedule" ? (
                  <>
                    <div className={styles.scheduleFilters}>
                      {Array.from({ length: 4 }, (_, index) => (
                        <Bar className={styles.pill} key={index} />
                      ))}
                    </div>
                    <div className={styles.dateControls}>
                      <Bar className={styles.dateArrowSmall} />
                      <Bar className={styles.dateSelect} />
                      <Bar className={styles.dateArrowSmall} />
                    </div>
                  </>
                ) : (
                  <>
                    <Bar className={styles.dateSelect} />
                    <Bar className={styles.count} />
                  </>
                )}
              </div>
            )}
            {variant === "games" ? (
              <div className={styles.gamesLayout}>
                <div className={styles.fixtureList}>
                  {Array.from({ length: 3 }, (_, index) => <FixtureCard key={index} />)}
                </div>
                <div className={styles.rail}>
                  <div className={styles.railPanel}>
                    <Bar className={styles.panelTitle} />
                    <Bar className={styles.detailRow} />
                    <Bar className={styles.detailRow} />
                  </div>
                  <div className={styles.railPanel}>
                    <Bar className={styles.panelTitle} />
                    <Bar className={styles.detailRow} />
                    <Bar className={styles.detailRow} />
                  </div>
                </div>
              </div>
            ) : (
              <div className={styles.fixtureList}>
                {Array.from({ length: 6 }, (_, index) => <FixtureCard key={index} />)}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

export function SectionSkeleton({
  rows = 3,
  compact = false,
}: {
  rows?: number;
  compact?: boolean;
}) {
  return (
    <div
      className={`${styles.sectionSkeleton} ${compact ? styles.sectionSkeletonCompact : ""}`}
      role="status"
      aria-busy="true"
    >
      <span className={styles.visuallyHidden}>Loading…</span>
      <div aria-hidden="true">
        {Array.from({ length: rows }, (_, index) => (
          <Bar
            className={`${styles.sectionRow} ${compact ? styles.sectionRowCompact : ""} ${index % 2 ? styles.sectionRowShort : ""}`}
            key={index}
          />
        ))}
      </div>
    </div>
  );
}
