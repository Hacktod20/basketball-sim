export type Conference = "east" | "west";
export type GameStatus = "live" | "scheduled" | "final";

export interface Team {
  id: string;
  abbreviation: string;
  name: string;
  conference: Conference;
  division: string;
  wins: number;
  losses: number;
  pointsFor: number;
  pointsAgainst: number;
}

export const teams: Team[] = [
  { id: "atl", abbreviation: "ATL", name: "Atlanta Hawks", conference: "east", division: "Southeast", wins: 11, losses: 8, pointsFor: 2241, pointsAgainst: 2202 },
  { id: "bkn", abbreviation: "BKN", name: "Brooklyn Nets", conference: "east", division: "Atlantic", wins: 8, losses: 12, pointsFor: 2137, pointsAgainst: 2190 },
  { id: "bos", abbreviation: "BOS", name: "Boston Celtics", conference: "east", division: "Atlantic", wins: 15, losses: 5, pointsFor: 2320, pointsAgainst: 2151 },
  { id: "cha", abbreviation: "CHA", name: "Charlotte Hornets", conference: "east", division: "Southeast", wins: 6, losses: 14, pointsFor: 2090, pointsAgainst: 2211 },
  { id: "chi", abbreviation: "CHI", name: "Chicago Bulls", conference: "east", division: "Central", wins: 9, losses: 11, pointsFor: 2201, pointsAgainst: 2220 },
  { id: "cle", abbreviation: "CLE", name: "Cleveland Cavaliers", conference: "east", division: "Central", wins: 13, losses: 7, pointsFor: 2240, pointsAgainst: 2156 },
  { id: "det", abbreviation: "DET", name: "Detroit Pistons", conference: "east", division: "Central", wins: 7, losses: 13, pointsFor: 2108, pointsAgainst: 2194 },
  { id: "ind", abbreviation: "IND", name: "Indiana Pacers", conference: "east", division: "Central", wins: 10, losses: 10, pointsFor: 2294, pointsAgainst: 2299 },
  { id: "mia", abbreviation: "MIA", name: "Miami Heat", conference: "east", division: "Southeast", wins: 10, losses: 10, pointsFor: 2162, pointsAgainst: 2154 },
  { id: "mil", abbreviation: "MIL", name: "Milwaukee Bucks", conference: "east", division: "Central", wins: 12, losses: 8, pointsFor: 2280, pointsAgainst: 2211 },
  { id: "nyk", abbreviation: "NYK", name: "New York Knicks", conference: "east", division: "Atlantic", wins: 12, losses: 8, pointsFor: 2204, pointsAgainst: 2156 },
  { id: "orl", abbreviation: "ORL", name: "Orlando Magic", conference: "east", division: "Southeast", wins: 12, losses: 8, pointsFor: 2182, pointsAgainst: 2105 },
  { id: "phi", abbreviation: "PHI", name: "Philadelphia 76ers", conference: "east", division: "Atlantic", wins: 11, losses: 9, pointsFor: 2247, pointsAgainst: 2203 },
  { id: "tor", abbreviation: "TOR", name: "Toronto Raptors", conference: "east", division: "Atlantic", wins: 7, losses: 13, pointsFor: 2144, pointsAgainst: 2212 },
  { id: "was", abbreviation: "WAS", name: "Washington Wizards", conference: "east", division: "Southeast", wins: 4, losses: 16, pointsFor: 2119, pointsAgainst: 2310 },
  { id: "dal", abbreviation: "DAL", name: "Dallas Mavericks", conference: "west", division: "Southwest", wins: 12, losses: 8, pointsFor: 2253, pointsAgainst: 2203 },
  { id: "den", abbreviation: "DEN", name: "Denver Nuggets", conference: "west", division: "Northwest", wins: 13, losses: 7, pointsFor: 2295, pointsAgainst: 2186 },
  { id: "gsw", abbreviation: "GSW", name: "Golden State Warriors", conference: "west", division: "Pacific", wins: 12, losses: 8, pointsFor: 2250, pointsAgainst: 2181 },
  { id: "hou", abbreviation: "HOU", name: "Houston Rockets", conference: "west", division: "Southwest", wins: 10, losses: 10, pointsFor: 2160, pointsAgainst: 2148 },
  { id: "lac", abbreviation: "LAC", name: "LA Clippers", conference: "west", division: "Pacific", wins: 9, losses: 11, pointsFor: 2143, pointsAgainst: 2155 },
  { id: "lal", abbreviation: "LAL", name: "Los Angeles Lakers", conference: "west", division: "Pacific", wins: 13, losses: 7, pointsFor: 2264, pointsAgainst: 2198 },
  { id: "mem", abbreviation: "MEM", name: "Memphis Grizzlies", conference: "west", division: "Southwest", wins: 8, losses: 12, pointsFor: 2158, pointsAgainst: 2212 },
  { id: "min", abbreviation: "MIN", name: "Minnesota Timberwolves", conference: "west", division: "Northwest", wins: 12, losses: 8, pointsFor: 2208, pointsAgainst: 2127 },
  { id: "nop", abbreviation: "NOP", name: "New Orleans Pelicans", conference: "west", division: "Southwest", wins: 6, losses: 14, pointsFor: 2169, pointsAgainst: 2258 },
  { id: "okc", abbreviation: "OKC", name: "Oklahoma City Thunder", conference: "west", division: "Northwest", wins: 15, losses: 5, pointsFor: 2301, pointsAgainst: 2114 },
  { id: "phx", abbreviation: "PHX", name: "Phoenix Suns", conference: "west", division: "Pacific", wins: 11, losses: 9, pointsFor: 2242, pointsAgainst: 2210 },
  { id: "por", abbreviation: "POR", name: "Portland Trail Blazers", conference: "west", division: "Northwest", wins: 7, losses: 13, pointsFor: 2142, pointsAgainst: 2247 },
  { id: "sac", abbreviation: "SAC", name: "Sacramento Kings", conference: "west", division: "Pacific", wins: 10, losses: 10, pointsFor: 2217, pointsAgainst: 2195 },
  { id: "sas", abbreviation: "SAS", name: "San Antonio Spurs", conference: "west", division: "Southwest", wins: 8, losses: 12, pointsFor: 2158, pointsAgainst: 2204 },
  { id: "uta", abbreviation: "UTA", name: "Utah Jazz", conference: "west", division: "Northwest", wins: 5, losses: 15, pointsFor: 2102, pointsAgainst: 2257 },
];

export interface PeriodScore {
  period: number;
  home: number;
  away: number;
}

export interface PreviewGame {
  id: string;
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
}

export const games: PreviewGame[] = [
  {
    id: "den-gsw-live",
    date: "2026-12-08",
    dateLabel: "Tue, Dec 8",
    tipoff: "10:00 PM",
    status: "live",
    homeTeamId: "gsw",
    awayTeamId: "den",
    homeScore: 98,
    awayScore: 94,
    period: 4,
    clock: "04:18",
    venue: "Chase Center",
    periods: [
      { period: 1, home: 24, away: 20 },
      { period: 2, home: 26, away: 27 },
      { period: 3, home: 24, away: 25 },
      { period: 4, home: 24, away: 22 },
    ],
  },
  {
    id: "bkn-mia-final",
    date: "2026-12-08",
    dateLabel: "Tue, Dec 8",
    tipoff: "7:30 PM",
    status: "final",
    homeTeamId: "mia",
    awayTeamId: "bkn",
    homeScore: 73,
    awayScore: 76,
    venue: "Kaseya Center",
    periods: [
      { period: 1, home: 16, away: 19 },
      { period: 2, home: 20, away: 18 },
      { period: 3, home: 19, away: 21 },
      { period: 4, home: 18, away: 18 },
    ],
  },
  {
    id: "phi-ind-upcoming",
    date: "2026-12-09",
    dateLabel: "Wed, Dec 9",
    tipoff: "7:00 PM",
    status: "scheduled",
    homeTeamId: "ind",
    awayTeamId: "phi",
    venue: "Gainbridge Fieldhouse",
  },
  {
    id: "nop-was-upcoming",
    date: "2026-12-09",
    dateLabel: "Wed, Dec 9",
    tipoff: "7:30 PM",
    status: "scheduled",
    homeTeamId: "was",
    awayTeamId: "nop",
    venue: "Capital One Arena",
  },
  {
    id: "lal-sac-upcoming",
    date: "2026-12-09",
    dateLabel: "Wed, Dec 9",
    tipoff: "10:00 PM",
    status: "scheduled",
    homeTeamId: "sac",
    awayTeamId: "lal",
    venue: "Golden 1 Center",
  },
  {
    id: "bos-nyk-final",
    date: "2026-12-07",
    dateLabel: "Mon, Dec 7",
    tipoff: "7:30 PM",
    status: "final",
    homeTeamId: "bos",
    awayTeamId: "nyk",
    homeScore: 104,
    awayScore: 99,
    venue: "Madison Square Garden",
    periods: [
      { period: 1, home: 25, away: 22 },
      { period: 2, home: 28, away: 26 },
      { period: 3, home: 24, away: 25 },
      { period: 4, home: 27, away: 26 },
    ],
  },
];

export interface PlayerLine {
  playerId: string;
  name: string;
  teamId: string;
  minutes: string;
  points: number;
  fieldGoals: string;
  threes: string;
  freeThrows: string;
  rebounds: number;
  assists: number;
  turnovers: number;
  fouls: number;
}

export type EngineEventType =
  | "SHOT_MADE"
  | "SHOT_MISSED"
  | "REBOUND"
  | "TURNOVER"
  | "FOUL_CALLED"
  | "SUBSTITUTION"
  | "PERIOD_STARTED"
  | "PERIOD_ENDED"
  | "GAME_FINAL"
  | "FREE_THROW_MADE";

export interface PreviewEvent {
  sequence: number;
  period: number;
  clock: string;
  teamId: string;
  eventType: EngineEventType;
  description: string;
  points?: number;
}

export interface TeamGameStats {
  fieldGoals: string;
  threes: string;
  freeThrows: string;
  rebounds: number;
  assists: number;
  turnovers: number;
  fouls: number;
}

export interface MatchDetail {
  gameId: string;
  homeStats: TeamGameStats;
  awayStats: TeamGameStats;
  players: PlayerLine[];
  events: PreviewEvent[];
  meetings: Array<{ date: string; homeTeamId: string; homeScore: number; awayTeamId: string; awayScore: number }>;
}

export const matchDetails: Record<string, MatchDetail> = {
  "den-gsw-live": {
    gameId: "den-gsw-live",
    homeStats: { fieldGoals: "36-72", threes: "13-34", freeThrows: "13-16", rebounds: 38, assists: 24, turnovers: 10, fouls: 17 },
    awayStats: { fieldGoals: "35-75", threes: "11-31", freeThrows: "13-16", rebounds: 35, assists: 21, turnovers: 12, fouls: 19 },
    players: [
      { playerId: "g1", name: "J. Carter", teamId: "gsw", minutes: "32:14", points: 32, fieldGoals: "11-20", threes: "5-10", freeThrows: "5-6", rebounds: 4, assists: 7, turnovers: 2, fouls: 2 },
      { playerId: "g2", name: "M. Ellis", teamId: "gsw", minutes: "29:08", points: 24, fieldGoals: "9-16", threes: "3-7", freeThrows: "3-4", rebounds: 6, assists: 5, turnovers: 1, fouls: 3 },
      { playerId: "g3", name: "D. Brooks", teamId: "gsw", minutes: "27:42", points: 18, fieldGoals: "7-13", threes: "2-4", freeThrows: "2-2", rebounds: 8, assists: 2, turnovers: 2, fouls: 4 },
      { playerId: "g4", name: "K. Moore", teamId: "gsw", minutes: "24:19", points: 14, fieldGoals: "5-10", threes: "2-5", freeThrows: "2-2", rebounds: 5, assists: 6, turnovers: 2, fouls: 2 },
      { playerId: "g5", name: "R. James", teamId: "gsw", minutes: "21:35", points: 10, fieldGoals: "4-8", threes: "1-3", freeThrows: "1-2", rebounds: 7, assists: 4, turnovers: 3, fouls: 3 },
      { playerId: "d1", name: "T. Walker", teamId: "den", minutes: "33:06", points: 27, fieldGoals: "10-19", threes: "3-8", freeThrows: "4-5", rebounds: 8, assists: 8, turnovers: 3, fouls: 2 },
      { playerId: "d2", name: "A. Cole", teamId: "den", minutes: "30:22", points: 21, fieldGoals: "8-15", threes: "2-5", freeThrows: "3-4", rebounds: 5, assists: 4, turnovers: 2, fouls: 4 },
      { playerId: "d3", name: "L. Green", teamId: "den", minutes: "27:44", points: 18, fieldGoals: "7-13", threes: "2-4", freeThrows: "2-2", rebounds: 9, assists: 2, turnovers: 2, fouls: 3 },
      { playerId: "d4", name: "P. Young", teamId: "den", minutes: "24:50", points: 15, fieldGoals: "6-11", threes: "2-4", freeThrows: "1-2", rebounds: 6, assists: 3, turnovers: 2, fouls: 5 },
      { playerId: "d5", name: "C. Hill", teamId: "den", minutes: "20:31", points: 13, fieldGoals: "4-9", threes: "2-5", freeThrows: "3-3", rebounds: 7, assists: 4, turnovers: 3, fouls: 3 },
    ],
    events: [
      { sequence: 194, period: 4, clock: "04:18", teamId: "gsw", eventType: "PERIOD_STARTED", description: "Fourth quarter underway" },
      { sequence: 193, period: 3, clock: "00:00", teamId: "den", eventType: "PERIOD_ENDED", description: "End of the third quarter" },
      { sequence: 192, period: 3, clock: "00:08", teamId: "den", eventType: "SHOT_MADE", description: "P. Young makes a 2-point shot", points: 2 },
      { sequence: 191, period: 3, clock: "00:24", teamId: "gsw", eventType: "REBOUND", description: "D. Brooks grabs the defensive rebound" },
      { sequence: 190, period: 3, clock: "00:41", teamId: "gsw", eventType: "SHOT_MISSED", description: "K. Moore misses a 3-point shot" },
      { sequence: 189, period: 3, clock: "01:02", teamId: "den", eventType: "TURNOVER", description: "Bad pass out of bounds" },
      { sequence: 188, period: 3, clock: "01:18", teamId: "gsw", eventType: "SHOT_MADE", description: "J. Carter makes a 3-point shot", points: 3 },
    ],
    meetings: [
      { date: "Nov 24, 2026", homeTeamId: "den", homeScore: 108, awayTeamId: "gsw", awayScore: 104 },
      { date: "Mar 18, 2026", homeTeamId: "gsw", homeScore: 112, awayTeamId: "den", awayScore: 106 },
      { date: "Jan 12, 2026", homeTeamId: "den", homeScore: 101, awayTeamId: "gsw", awayScore: 99 },
    ],
  },
  "bkn-mia-final": {
    gameId: "bkn-mia-final",
    homeStats: { fieldGoals: "27-66", threes: "7-24", freeThrows: "12-15", rebounds: 42, assists: 18, turnovers: 13, fouls: 20 },
    awayStats: { fieldGoals: "28-68", threes: "8-27", freeThrows: "12-14", rebounds: 39, assists: 20, turnovers: 11, fouls: 18 },
    players: [
      { playerId: "m1", name: "J. Perry", teamId: "mia", minutes: "34:08", points: 22, fieldGoals: "8-16", threes: "2-5", freeThrows: "4-4", rebounds: 7, assists: 4, turnovers: 2, fouls: 3 },
      { playerId: "m2", name: "T. Lane", teamId: "mia", minutes: "31:26", points: 17, fieldGoals: "6-14", threes: "2-6", freeThrows: "3-4", rebounds: 5, assists: 5, turnovers: 3, fouls: 4 },
      { playerId: "m3", name: "A. Miles", teamId: "mia", minutes: "27:18", points: 14, fieldGoals: "5-11", threes: "1-3", freeThrows: "3-4", rebounds: 10, assists: 3, turnovers: 2, fouls: 3 },
      { playerId: "m4", name: "D. Stone", teamId: "mia", minutes: "25:40", points: 11, fieldGoals: "4-9", threes: "1-4", freeThrows: "2-2", rebounds: 8, assists: 2, turnovers: 3, fouls: 4 },
      { playerId: "m5", name: "C. West", teamId: "mia", minutes: "21:02", points: 9, fieldGoals: "4-7", threes: "1-2", freeThrows: "0-1", rebounds: 6, assists: 4, turnovers: 3, fouls: 4 },
      { playerId: "b1", name: "R. King", teamId: "bkn", minutes: "35:04", points: 20, fieldGoals: "8-18", threes: "2-6", freeThrows: "2-2", rebounds: 6, assists: 6, turnovers: 2, fouls: 2 },
      { playerId: "b2", name: "M. Price", teamId: "bkn", minutes: "32:11", points: 18, fieldGoals: "7-15", threes: "2-5", freeThrows: "2-3", rebounds: 8, assists: 4, turnovers: 2, fouls: 3 },
      { playerId: "b3", name: "S. Ford", teamId: "bkn", minutes: "28:36", points: 15, fieldGoals: "5-12", threes: "2-5", freeThrows: "3-3", rebounds: 7, assists: 3, turnovers: 3, fouls: 4 },
      { playerId: "b4", name: "L. Grant", teamId: "bkn", minutes: "25:20", points: 13, fieldGoals: "5-11", threes: "1-4", freeThrows: "2-2", rebounds: 9, assists: 2, turnovers: 1, fouls: 4 },
      { playerId: "b5", name: "K. Bell", teamId: "bkn", minutes: "19:48", points: 10, fieldGoals: "3-8", threes: "1-3", freeThrows: "3-4", rebounds: 9, assists: 5, turnovers: 3, fouls: 5 },
    ],
    events: [
      { sequence: 182, period: 4, clock: "00:00", teamId: "bkn", eventType: "GAME_FINAL", description: "Brooklyn wins by three" },
      { sequence: 181, period: 4, clock: "00:03", teamId: "bkn", eventType: "FREE_THROW_MADE", description: "K. Bell makes a free throw", points: 1 },
      { sequence: 180, period: 4, clock: "00:08", teamId: "mia", eventType: "SHOT_MISSED", description: "J. Perry misses a 3-point shot" },
      { sequence: 179, period: 4, clock: "00:21", teamId: "bkn", eventType: "REBOUND", description: "L. Grant grabs the defensive rebound" },
      { sequence: 178, period: 4, clock: "00:31", teamId: "mia", eventType: "FOUL_CALLED", description: "Personal foul on C. West" },
    ],
    meetings: [
      { date: "Dec 8, 2026", homeTeamId: "mia", homeScore: 73, awayTeamId: "bkn", awayScore: 76 },
      { date: "Mar 22, 2026", homeTeamId: "bkn", homeScore: 101, awayTeamId: "mia", awayScore: 96 },
      { date: "Jan 30, 2026", homeTeamId: "mia", homeScore: 108, awayTeamId: "bkn", awayScore: 99 },
    ],
  },
};

export function getTeam(teamId: string): Team | undefined {
  return teams.find((team) => team.id === teamId);
}

export function getGame(gameId: string): PreviewGame | undefined {
  return games.find((game) => game.id === gameId);
}
