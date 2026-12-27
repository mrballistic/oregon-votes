from dataclasses import dataclass
from functools import cache
from typing import Literal

from orvotes.elections import general_election_day
from orvotes.lookups import load_yaml

Chamber = Literal["congress", "or-senate", "or-house"]
DISTRICTS: dict[Chamber, dict[int, int]] = {  # seats by first year of each apportionment
    "congress": {1992: 5, 2022: 6},
    "or-senate": {1992: 30},
    "or-house": {1992: 60},
}


def seats(chamber: Chamber, year: int) -> int:
    return next(n for first, n in reversed(DISTRICTS[chamber].items()) if year >= first)


@dataclass(frozen=True)
class Plan:
    id: str
    chamber: Chamber
    first_year: int
    last_year: int
    source: str

    @property
    def districts(self) -> int:
        return seats(self.chamber, self.first_year)

    @property
    def elections(self) -> list[str]:
        years = range(self.first_year, self.last_year + 1, 2)
        return [f"{general_election_day(year)}_general" for year in years]


@cache
def load_plans() -> tuple[Plan, ...]:
    return tuple(Plan(**item) for item in load_yaml("plans.yaml"))
