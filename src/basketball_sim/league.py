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
    ("atlantic", "bos", "S. Boston Celtics", Conference.EAST, "America/New_York"),
    ("atlantic", "bkn", "S. Brooklyn Nets", Conference.EAST, "America/New_York"),
    ("atlantic", "nyk", "S. New York Knicks", Conference.EAST, "America/New_York"),
    ("atlantic", "phi", "S. Philadelphia 76ers", Conference.EAST, "America/New_York"),
    ("atlantic", "tor", "S. Toronto Raptors", Conference.EAST, "America/Toronto"),
    ("central", "chi", "S. Chicago Bulls", Conference.EAST, "America/Chicago"),
    ("central", "cle", "S. Cleveland Cavaliers", Conference.EAST, "America/New_York"),
    ("central", "det", "S. Detroit Pistons", Conference.EAST, "America/Detroit"),
    ("central", "ind", "S. Indiana Pacers", Conference.EAST, "America/Indiana/Indianapolis"),
    ("central", "mil", "S. Milwaukee Bucks", Conference.EAST, "America/Chicago"),
    ("southeast", "atl", "S. Atlanta Hawks", Conference.EAST, "America/New_York"),
    ("southeast", "cha", "S. Charlotte Hornets", Conference.EAST, "America/New_York"),
    ("southeast", "mia", "S. Miami Heat", Conference.EAST, "America/New_York"),
    ("southeast", "orl", "S. Orlando Magic", Conference.EAST, "America/New_York"),
    ("southeast", "was", "S. Washington Wizards", Conference.EAST, "America/New_York"),
    ("northwest", "den", "S. Denver Nuggets", Conference.WEST, "America/Denver"),
    ("northwest", "min", "S. Minnesota Timberwolves", Conference.WEST, "America/Chicago"),
    ("northwest", "okc", "S. Oklahoma City Thunder", Conference.WEST, "America/Chicago"),
    ("northwest", "por", "S. Portland Trail Blazers", Conference.WEST, "America/Los_Angeles"),
    ("northwest", "uta", "S. Utah Jazz", Conference.WEST, "America/Denver"),
    ("pacific", "gsw", "S. Golden State Warriors", Conference.WEST, "America/Los_Angeles"),
    ("pacific", "lac", "S. LA Clippers", Conference.WEST, "America/Los_Angeles"),
    ("pacific", "lal", "S. LA Lakers", Conference.WEST, "America/Los_Angeles"),
    ("pacific", "phx", "S. Phoenix Suns", Conference.WEST, "America/Phoenix"),
    ("pacific", "sac", "S. Sacramento Kings", Conference.WEST, "America/Los_Angeles"),
    ("southwest", "dal", "S. Dallas Mavericks", Conference.WEST, "America/Chicago"),
    ("southwest", "hou", "S. Houston Rockets", Conference.WEST, "America/Chicago"),
    ("southwest", "mem", "S. Memphis Grizzlies", Conference.WEST, "America/Chicago"),
    ("southwest", "nop", "S. New Orleans Pelicans", Conference.WEST, "America/Chicago"),
    ("southwest", "sas", "S. San Antonio Spurs", Conference.WEST, "America/Chicago"),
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
