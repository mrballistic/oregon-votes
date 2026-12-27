"""Join county and precinct votes into one table, with the official totals to check against."""

import pandas as pd

from orvotes.models import RESULT_COLUMNS
from orvotes.normalize.abstract import read_abstract
from orvotes.normalize.ballots import Ballot, load_ballots
from orvotes.normalize.precinct_votes import read_votes
from orvotes.normalize.rows import WRITE_INS, vote_rows
from orvotes.parallel import run_all
from orvotes.paths import PIPELINE_DIR, Paths
from orvotes.precincts import precinct_maps
from orvotes.text import curly

ABSTRACTS = "S1"

_CONTEST = ["election_id", "contest_id"]


def normalize_all(paths: Paths) -> None:
    """Write every result, and the official statewide totals, to the build folder."""
    ballots = load_ballots(paths.raw)
    counties = run_all(_county_rows, [(paths, name, ballot) for name, ballot in ballots.items()])
    maps = [m for m in precinct_maps(paths) if m.election in ballots]
    precincts = run_all(read_votes, [(paths, m, ballots[m.election]) for m in maps])

    county = pd.concat(counties, ignore_index=True)
    results = pd.concat([county, *precincts], ignore_index=True)[RESULT_COLUMNS]
    results = results.assign(candidate=results["candidate"].map(curly))
    paths.build.mkdir(parents=True, exist_ok=True)
    results.to_parquet(paths.build / "results.parquet", index=False)
    official = official_totals(results)
    official.to_parquet(paths.build / "official.parquet", index=False)
    precinct = results[results["geography"] == "precinct"]
    omitted_votes(precinct, official).to_parquet(paths.build / "omitted.parquet", index=False)


def _county_rows(paths: Paths, name: str, ballot: Ballot) -> pd.DataFrame:
    transcribed = paths.raw / "transcribed"
    folder = transcribed if transcribed.exists() else PIPELINE_DIR / "transcribed"
    found = read_abstract(paths.raw / ABSTRACTS / f"{name}.pdf", ballot, folder / f"{name}.txt")
    frames = []
    for key, votes in found.items():
        contest = ballot[key]
        candidates = [*contest.candidates, WRITE_INS][: len(next(iter(votes.values())))]
        frames.append(vote_rows(contest, candidates, votes, ABSTRACTS))
    return pd.concat(frames, ignore_index=True)


def official_totals(results: pd.DataFrame) -> pd.DataFrame:
    """Statewide totals, which the reader has already checked against the printed ones."""
    county = results[results["geography"] == "county"]
    keys = [*_CONTEST, "candidate", "party", "source_id"]
    totals = county.groupby(keys, sort=False)["votes"].sum().reset_index()
    return totals.rename(columns={"source_id": "source"}).astype({"votes": "Int64"})


def omitted_votes(precinct: pd.DataFrame, official: pd.DataFrame) -> pd.DataFrame:
    """Votes in the official total that the precinct map leaves out, per contest."""
    totals = official.groupby(_CONTEST)["votes"].sum().rename("official")
    found = precinct.groupby(_CONTEST)["votes"].sum().rename("found")
    both = pd.concat([totals, found], axis=1, join="inner")
    omitted = (both["official"] - both["found"]).clip(lower=0).astype("int64")
    return pd.DataFrame({"omitted_votes": omitted}).reset_index()
