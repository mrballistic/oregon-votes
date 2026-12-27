"""Turn votes by county or precinct into rows of the results table."""

import pandas as pd

from orvotes.lookups import office_of
from orvotes.models import RESULT_COLUMNS
from orvotes.normalize.ballots import Candidate, Contest

# Every write-in the abstract does not name, from its "Misc." column.
WRITE_INS = Candidate("Write-In", "WRI")


def vote_rows(
    contest: Contest,
    candidates: list[Candidate],
    votes: dict[str, list[int]],
    source_id: str,
    vintage: str | None = None,
) -> pd.DataFrame:
    """One row per unit and candidate; `votes` is by unit, in the order of `candidates`."""
    office, district = office_of(contest.id)
    ever = [any(column) for column in zip(*votes.values(), strict=True)]
    units = list(votes)
    frames = [
        pd.DataFrame(
            {
                "unit_id": units,
                "candidate": candidate.name,
                "party": candidate.party,
                "votes": [votes[unit][i] for unit in units],
            }
        )
        for i, candidate in enumerate(candidates)
        if ever[i]
    ]
    rows = pd.concat(frames, ignore_index=True)
    election = contest.election
    return rows.assign(
        election_id=election.id,
        election_date=election.date,
        election_type=election.type,
        primary_party=election.primary_party,
        contest_id=contest.id,
        office=office.code,
        district=pd.Series(district, index=rows.index, dtype="Int64"),
        geography="precinct" if vintage else "county",
        county_id=rows["unit_id"].str.rpartition(":")[2].str[:5],
        vintage=vintage,
        source_id=source_id,
    )[RESULT_COLUMNS]
