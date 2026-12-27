from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from orvotes.models import ElectionType


@dataclass(frozen=True)
class Election:
    date: str
    type: ElectionType
    primary_party: Literal["DEM", "REP"] | None = None

    @property
    def id(self) -> str:
        suffix = f"-{self.primary_party.lower()}" if self.primary_party else ""
        return f"{self.date}_{self.type}{suffix}"


def general_election_day(year: int) -> str:
    """The Tuesday after the first Monday in November."""
    first = date(year, 11, 1)
    monday = first + timedelta(days=(7 - first.weekday()) % 7)
    return (monday + timedelta(days=1)).isoformat()
