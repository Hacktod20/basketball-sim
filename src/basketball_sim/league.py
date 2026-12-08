"""Versioned NBA-format franchise seed data."""

from dataclasses import dataclass
from enum import StrEnum


class Conference(StrEnum):
    EAST = "east"
    WEST = "west"


@dataclass(frozen=True, slots=True)
class Team:
    id: str
    display_name: str
    conference: Conference
    division: str
    venue_timezone: str


_TEAM_ROWS = (
    ("atlantic", "bos", "Boston Celtics", Conference.EAST, "America/New_York"),
    ("atlantic", "bkn", "Brooklyn Nets", Conference.EAST, "America/New_York"),
    ("atlantic", "nyk", "New York Knicks", Conference.EAST, "America/New_York"),
    ("atlantic", "phi", "Philadelphia 76ers", Conference.EAST, "America/New_York"),
    ("atlantic", "tor", "Toronto Raptors", Conference.EAST, "America/Toronto"),
    ("central", "chi", "Chicago Bulls", Conference.EAST, "America/Chicago"),
    ("central", "cle", "Cleveland Cavaliers", Conference.EAST, "America/New_York"),
    ("central", "det", "Detroit Pistons", Conference.EAST, "America/Detroit"),
    ("central", "ind", "Indiana Pacers", Conference.EAST, "America/Indiana/Indianapolis"),
    ("central", "mil", "Milwaukee Bucks", Conference.EAST, "America/Chicago"),
    ("southeast", "atl", "Atlanta Hawks", Conference.EAST, "America/New_York"),
    ("southeast", "cha", "Charlotte Hornets", Conference.EAST, "America/New_York"),
    ("southeast", "mia", "Miami Heat", Conference.EAST, "America/New_York"),
    ("southeast", "orl", "Orlando Magic", Conference.EAST, "America/New_York"),
    ("southeast", "was", "Washington Wizards", Conference.EAST, "America/New_York"),
    ("northwest", "den", "Denver Nuggets", Conference.WEST, "America/Denver"),
    ("northwest", "min", "Minnesota Timberwolves", Conference.WEST, "America/Chicago"),
    ("northwest", "okc", "Oklahoma City Thunder", Conference.WEST, "America/Chicago"),
    ("northwest", "por", "Portland Trail Blazers", Conference.WEST, "America/Los_Angeles"),
    ("northwest", "uta", "Utah Jazz", Conference.WEST, "America/Denver"),
    ("pacific", "gsw", "Golden State Warriors", Conference.WEST, "America/Los_Angeles"),
    ("pacific", "lac", "LA Clippers", Conference.WEST, "America/Los_Angeles"),
    ("pacific", "lal", "Los Angeles Lakers", Conference.WEST, "America/Los_Angeles"),
    ("pacific", "phx", "Phoenix Suns", Conference.WEST, "America/Phoenix"),
    ("pacific", "sac", "Sacramento Kings", Conference.WEST, "America/Los_Angeles"),
    ("southwest", "dal", "Dallas Mavericks", Conference.WEST, "America/Chicago"),
    ("southwest", "hou", "Houston Rockets", Conference.WEST, "America/Chicago"),
    ("southwest", "mem", "Memphis Grizzlies", Conference.WEST, "America/Chicago"),
    ("southwest", "nop", "New Orleans Pelicans", Conference.WEST, "America/Chicago"),
    ("southwest", "sas", "San Antonio Spurs", Conference.WEST, "America/Chicago"),
)


def nba_team_seed() -> tuple[Team, ...]:
    """Return fresh immutable team records for the NBA-format seed."""
    return tuple(
        Team(
            id=team_id,
            display_name=name,
            conference=conference,
            division=division,
            venue_timezone=tz,
        )
        for division, team_id, name, conference, tz in _TEAM_ROWS
    )
