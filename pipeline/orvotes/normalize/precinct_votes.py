"""Votes by precinct, matched to the candidates in ballots.yaml."""

import re

import pandas as pd

from orvotes.errors import StageError
from orvotes.normalize.ballots import Ballot, Candidate
from orvotes.normalize.rows import WRITE_INS, vote_rows
from orvotes.paths import Paths
from orvotes.precincts import PrecinctMap, read_precincts

# The 2024 map counts everyone but the two major candidates together.
THE_REST = Candidate("All other candidates", "OTH")

_OFFICES = {
    "PRE": "president",
    "USS": "us-senate",
    "GOV": "governor",
    "SOS": "secretary-of-state",
    "TRE": "treasurer",
    "ATG": "attorney-general",
}
_MISSPELLED = {"G16TRERDUG": "G16TRERGUD"}  # Gudman
_COLUMN = re.compile(r"G\d\d(?P<office>[A-Z]{3})(?P<party>[A-Z])(?P<surname>[A-Z]{3})")


def read_votes(paths: Paths, item: PrecinctMap, ballot: Ballot) -> pd.DataFrame:
    units = read_precincts(paths, item).drop(columns=["geometry", "county_id", "name"])
    units = units.set_index("unit_id")
    if item.source_id == "S3":
        contest = ballot["president"]
        by_party = {c.party: c for c in contest.candidates}
        rest = units["votes_total"] - units["votes_dem"] - units["votes_rep"]
        if (rest < 0).any():
            raise StageError(4, f"{item.file}: a precinct's parts are more than its total")
        votes = pd.concat([units["votes_dem"], units["votes_rep"], rest], axis=1)
        candidates = [by_party["DEM"], by_party["REP"], THE_REST]
        return vote_rows(contest, candidates, _by_unit(votes), item.source_id, item.vintage)

    columns: dict[str, list[str]] = {}
    for column in units:
        match = _COLUMN.fullmatch(str(column))
        if match is None or _OFFICES.get(match["office"]) not in ballot:
            raise StageError(4, f"{item.file}: {column} is not a race on the ballot")
        columns.setdefault(_OFFICES[match["office"]], []).append(str(column))
    frames = []
    for contest_id, found in columns.items():
        contest = ballot[contest_id]
        candidates = [_candidate(column, contest.candidates, item.file) for column in found]
        if set(candidates) != {*contest.candidates, WRITE_INS} or len(set(candidates)) < len(found):
            raise StageError(4, f"{item.file}: {contest_id} does not have the ballot's candidates")
        votes = _by_unit(units[found])
        frames.append(vote_rows(contest, candidates, votes, item.source_id, item.vintage))
    return pd.concat(frames, ignore_index=True)


def _by_unit(votes: pd.DataFrame) -> dict[str, list[int]]:
    return dict(zip(votes.index, votes.to_numpy().tolist(), strict=True))


def _candidate(column: str, candidates: tuple[Candidate, ...], file: str) -> Candidate:
    """The candidate a column such as G16PREDCLI stands for: President, D, Clinton."""
    start = _MISSPELLED.get(column, column)[-3:]
    if column.endswith("OWRI"):
        return WRITE_INS
    found = [
        c
        for c in candidates
        if any(w.upper().startswith(start) for w in c.name.removesuffix(" Jr.").split()[1:])
    ]
    if len(found) != 1:
        raise StageError(4, f"{file}: {column} matches {len(found)} candidates")
    return found[0]
