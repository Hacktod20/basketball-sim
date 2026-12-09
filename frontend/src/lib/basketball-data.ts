export type Conference = "east" | "west";
export type GameStatus = "live" | "scheduled" | "final";

export interface Team {
  id: string;
  abbreviation: string;
  name: string;
  conference?: Conference;
  division?: string;
  wins?: number;
  losses?: number;
  pointsFor?: number;
  pointsAgainst?: number;
  venue?: { name: string | null; timezone: string };
  logoPath?: string | null;
}

export interface PeriodScore {
  period: number;
  home: number;
  away: number;
}

export interface Game {
  id: string;
  roundNumber: number | null;
  tipoffAt: string;
  date: string;
  dateLabel: string;
  tipoff: string;
  status: GameStatus;
  homeTeamId: string;
  awayTeamId: string;
  homeScore?: number;
  awayScore?: number;
  period?: number;
  clock?: string;
  venue: string;
  periods?: PeriodScore[];
  homeTeam?: Team;
  awayTeam?: Team;
}

export interface ApiTeamDto {
  id: string;
  name: string;
  abbreviation: string | null;
  conference: string;
  division: string;
  venue: { name: string | null; timezone: string };
  logo_path: string | null;
  wins: number;
  losses: number;
  points_for?: number;
  points_against?: number;
}

export interface ApiFixtureDto {
  id: string;
  season_id: string;
  stage: string;
  round_number: number | null;
  status: string;
  tipoff_at: string;
  home_team: {
    id: string;
    name: string;
    abbreviation: string | null;
    logo_path: string | null;
  };
  away_team: {
    id: string;
    name: string;
    abbreviation: string | null;
    logo_path: string | null;
  };
  match: null | {
    id: string;
    status: string;
    home_points: number | null;
    away_points: number | null;
    period: number | null;
    game_clock_remaining_seconds: number | null;
    event_sequence: number;
    started_at?: string | null;
    finished_at?: string | null;
    period_scores?: Array<{
      period: number;
      home_points: number;
      away_points: number;
    }>;
  };
}

export interface ApiWorldDto {
  id: string;
  status: string;
  simulation_time: string;
  active_matches: number;
  scheduled_fixtures: number;
  completed_matches: number;
  current_season_id: string | null;
  current_round: {
    round_number: number;
    status: "active" | "intermission";
    activated_at: string | null;
    completed_at: string | null;
    break_ends_at: string | null;
  } | null;
  round_count: number;
  last_completed_round_number: number | null;
}

export interface ApiCompetitionDto {
  id: string;
  name: string;
  model: string;
  season_count: number;
  first_scheduled_at: string | null;
  last_scheduled_at: string | null;
}

export interface ApiStandingsEntry {
  team: ApiTeamDto;
  wins: number;
  losses: number;
  games_played: number;
  win_percentage: number | null;
  points_for: number;
  points_against: number;
  point_differential: number;
  conference_rank: number;
  games_back: number | null;
}

export interface ApiStandingsResponse {
  competition_id: string;
  season_id: string | null;
  ranking_basis: string[];
  data: ApiStandingsEntry[];
}

export interface ApiSeasonDto {
  id: string;
  competition_id: string;
  is_current: boolean;
  scheduled_start: string | null;
  scheduled_end: string | null;
  scheduled_fixtures: number;
  live_matches: number;
  completed_matches: number;
  stage_count: number;
  stages: string[];
}

export interface ApiMatchSnapshot {
  schema_version: 1;
  match: {
    id: string;
    status: string;
    home_points: number | null;
    away_points: number | null;
    period: number;
    game_clock_remaining_seconds: number | null;
    event_sequence: number;
    started_at: string | null;
    finished_at: string | null;
    fixture_id: string;
    competition_id: string;
    season_id: string;
    stage: string;
    round_number: number | null;
    tipoff_at: string;
    home_team: ApiFixtureDto["home_team"];
    away_team: ApiFixtureDto["away_team"];
    active_lineups: Record<string, string[]>;
    period_scores: Array<{
      period: number;
      home_points: number;
      away_points: number;
    }>;
  };
}

export interface ApiBoxScoreRow {
  player_id: string;
  player_name: string;
  position: string | null;
  team_id: string;
  team_name: string;
  points: number;
  field_goals_made: number;
  field_goals_attempted: number;
  three_pointers_made: number;
  three_pointers_attempted: number;
  free_throws_made: number;
  free_throws_attempted: number;
  rebounds: number;
  assists: number;
  turnovers: number;
  minutes_seconds: number;
  personal_fouls: number;
}

export interface ApiBoxScoreResponse {
  match_id: string;
  event_sequence: number;
  statistics_source: "simulation_world";
  data: ApiBoxScoreRow[];
}

export interface ApiMatchEvent {
  event_id: string;
  sequence: number;
  event_type: string;
  period: number;
  game_clock_remaining_seconds: number;
  team_id: string | null;
  player_id: string | null;
  points: number;
  details: Record<string, string | number | boolean | null>;
  occurred_at?: string;
}

export interface ApiMatchEventsResponse {
  match_id: string;
  data: ApiMatchEvent[];
  pagination: {
    limit: number;
    next_cursor: number | null;
    current_sequence: number;
  };
}

export interface ApiMatchUpdate {
  schema_version: 1;
  match_id: string;
  events: ApiMatchEvent[];
  match_state: {
    status: string;
    home_points: number;
    away_points: number;
    period: number;
    game_clock_remaining_seconds: number | null;
    event_sequence: number;
    started_at: string | null;
    finished_at: string | null;
  };
  box_score_version: number;
}

function conferenceFromApi(value: string): Conference {
  return value.toLowerCase() === "west" ? "west" : "east";
}

export function mapApiTeam(team: ApiTeamDto): Team {
  return {
    id: team.id,
    abbreviation: team.abbreviation ?? team.id.toUpperCase(),
    name: team.name,
    conference: conferenceFromApi(team.conference),
    division: team.division,
    wins: team.wins,
    losses: team.losses,
    pointsFor: team.points_for ?? 0,
    pointsAgainst: team.points_against ?? 0,
    venue: team.venue,
    logoPath: team.logo_path,
  };
}

export function dateKeyInTimeZone(value: Date, timeZone: string): string {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(value);
  const part = (type: string) => parts.find((entry) => entry.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}

export function dateFromDateKey(value: string, timeZone: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  const targetTime = Date.UTC(year!, month! - 1, day!, 12);
  let timestamp = targetTime;
  for (let attempt = 0; attempt < 3; attempt += 1) {
    const parts = new Intl.DateTimeFormat("en-US", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).formatToParts(new Date(timestamp));
    const part = (type: string) =>
      Number(parts.find((entry) => entry.type === type)?.value);
    const representedTime = Date.UTC(
      part("year"),
      part("month") - 1,
      part("day"),
      part("hour"),
      part("minute"),
    );
    const adjustedTimestamp = timestamp + targetTime - representedTime;
    if (adjustedTimestamp === timestamp) break;
    timestamp = adjustedTimestamp;
  }
  return new Date(timestamp);
}

export function addCalendarDays(
  value: Date,
  days: number,
  timeZone: string,
): Date {
  const [year, month, day] = dateKeyInTimeZone(value, timeZone)
    .split("-")
    .map(Number);
  const nextDate = new Date(Date.UTC(year!, month! - 1, day! + days, 12));
  const nextKey = [
    nextDate.getUTCFullYear(),
    String(nextDate.getUTCMonth() + 1).padStart(2, "0"),
    String(nextDate.getUTCDate()).padStart(2, "0"),
  ].join("-");
  return dateFromDateKey(nextKey, timeZone);
}

export function addDateKeyDays(value: string, days: number): string {
  const [year, month, day] = value.split("-").map(Number);
  const nextDate = new Date(Date.UTC(year!, month! - 1, day! + days));
  return [
    nextDate.getUTCFullYear(),
    String(nextDate.getUTCMonth() + 1).padStart(2, "0"),
    String(nextDate.getUTCDate()).padStart(2, "0"),
  ].join("-");
}

export function earliestSeasonDate(
  seasons: ApiSeasonDto[],
  timeZone: string,
): Date | undefined {
  const starts = seasons
    .map((season) => season.scheduled_start)
    .filter((value): value is string => value !== null)
    .map((value) => Date.parse(value))
    .filter(Number.isFinite);
  if (starts.length === 0) return undefined;
  return dateFromDateKey(
    dateKeyInTimeZone(new Date(Math.min(...starts)), timeZone),
    timeZone,
  );
}

function displayClock(seconds: number | null): string | undefined {
  if (seconds === null) return undefined;
  const safeSeconds = Math.max(0, seconds);
  return `${Math.floor(safeSeconds / 60)}:${String(safeSeconds % 60).padStart(2, "0")}`;
}

function gameStatus(status: string): GameStatus {
  if (status === "running" || status === "live") return "live";
  if (status === "finished" || status === "final") return "final";
  return "scheduled";
}

export function mapApiFixture(
  fixture: ApiFixtureDto,
  timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
): Game {
  const tipoff = new Date(fixture.tipoff_at);
  const homeTeam: Team = {
    id: fixture.home_team.id,
    name: fixture.home_team.name,
    abbreviation: fixture.home_team.abbreviation ?? fixture.home_team.id.toUpperCase(),
    logoPath: fixture.home_team.logo_path,
  };
  const awayTeam: Team = {
    id: fixture.away_team.id,
    name: fixture.away_team.name,
    abbreviation: fixture.away_team.abbreviation ?? fixture.away_team.id.toUpperCase(),
    logoPath: fixture.away_team.logo_path,
  };
  const status = gameStatus(fixture.match?.status ?? fixture.status);
  const roundNumber = fixture.round_number;
  const formattedDate = new Intl.DateTimeFormat("en-US", {
    month: "numeric",
    day: "numeric",
    timeZone,
  }).format(tipoff);
  const tipoffLabel = new Intl.DateTimeFormat("en-US", {
    hour: "numeric",
    minute: "2-digit",
    timeZone,
  }).format(tipoff);
  const periodScores = fixture.match?.period_scores
    ?.filter((period) => Number.isInteger(period.period) && period.period > 0)
    .map((period) => ({
      period: period.period,
      home: period.home_points,
      away: period.away_points,
    }));
  return {
    id: fixture.match?.id ?? fixture.id,
    roundNumber,
    tipoffAt: fixture.tipoff_at,
    date: roundNumber === null ? dateKeyInTimeZone(tipoff, timeZone) : `round-${roundNumber}`,
    dateLabel: roundNumber === null ? formattedDate : `Round ${roundNumber}`,
    tipoff: roundNumber === null ? tipoffLabel : `Round ${roundNumber}`,
    status,
    homeTeamId: homeTeam.id,
    awayTeamId: awayTeam.id,
    homeScore: fixture.match?.home_points ?? undefined,
    awayScore: fixture.match?.away_points ?? undefined,
    period: fixture.match?.period ?? undefined,
    clock: displayClock(fixture.match?.game_clock_remaining_seconds ?? null),
    venue: "Venue information not recorded",
    periods: periodScores,
    homeTeam,
    awayTeam,
  };
}

export function mapApiStandings(entry: ApiStandingsEntry): Team {
  return {
    ...mapApiTeam(entry.team),
    wins: entry.wins,
    losses: entry.losses,
    pointsFor: entry.points_for,
    pointsAgainst: entry.points_against,
  };
}
