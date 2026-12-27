"""Check precinct votes against the state's county returns, and results against the map."""

from typing import Any

import geopandas as gpd
import pandas as pd

from orvotes.errors import StageError
from orvotes.jsonfile import write_json
from orvotes.normalize.precinct_votes import THE_REST
from orvotes.paths import Paths
from orvotes.precincts import VINTAGES

MAX_PERCENT = 0.5
# A candidate with a few hundred votes can be far off in percent and still not matter.
MAX_SHARE_OF_CONTEST = 0.0005
# In a county, the largest gap for one candidate, as a share of all votes in the race there.
MAX_SHARE_OF_COUNTY = 0.005
MIN_COUNTY_GAP = 5

_CONTEST = ["election_id", "contest_id"]
_CANDIDATE = [*_CONTEST, "candidate"]


def validate_all(paths: Paths) -> None:
    """Write reconciliation.json and coverage.json; fail on any serious mismatch."""
    results = pd.read_parquet(paths.build / "results.parquet")
    precinct = results[results["geography"] == "precinct"]
    shapes = {
        name: set(gpd.read_parquet(paths.build / "geo" / f"{name}.parquet")[column])
        for name, column in [*((v, "unit_id") for v in VINTAGES), ("counties", "county_id")]
    }
    write_json(paths.publish / "coverage.json", {"rows": _coverage(results, shapes)})
    county = _like_precincts(results[results["geography"] == "county"], precinct)
    problems = _reconcile(paths, precinct, county)
    problems += _county_gaps(precinct, county)
    problems += _units_off_the_map(precinct, shapes)
    if problems:
        raise StageError(6, "\n".join(problems))


def _like_precincts(county: pd.DataFrame, precinct: pd.DataFrame) -> pd.DataFrame:
    """County rows for races with precincts, with the small candidates joined if they are there."""
    county = county.merge(precinct[_CONTEST].drop_duplicates(), on=_CONTEST)
    has_rest = precinct.loc[precinct["candidate"] == THE_REST.name, _CONTEST].drop_duplicates()
    joined = pd.MultiIndex.from_frame(county[_CONTEST]).isin(pd.MultiIndex.from_frame(has_rest))
    named = pd.MultiIndex.from_frame(county[_CANDIDATE]).isin(
        pd.MultiIndex.from_frame(precinct[_CANDIDATE].drop_duplicates())
    )
    return county.assign(candidate=county["candidate"].mask(joined & ~named, THE_REST.name))


def _side_by_side(precinct: pd.DataFrame, county: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    both = pd.concat(
        [
            county.groupby(keys)["votes"].sum().rename("comparison"),
            precinct.groupby(keys)["votes"].sum().rename("published"),
        ],
        axis=1,
    )
    return both.fillna(0).astype("int64").reset_index()


def _reconcile(paths: Paths, precinct: pd.DataFrame, county: pd.DataFrame) -> list[str]:
    sides = _side_by_side(precinct, county, _CANDIDATE).sort_values(
        [*_CONTEST, "comparison"], ascending=[True, True, False], kind="stable"
    )
    totals = sides.groupby(_CONTEST)["comparison"].transform("sum")
    source = county.groupby("election_id")["source_id"].first()
    rows: list[dict[str, Any]] = []
    problems: list[str] = []
    for row, contest_total in zip(sides.to_dict("records"), totals, strict=True):
        published, official = int(row["published"]), int(row["comparison"])
        diff = published - official
        percent = round(diff / official * 100, 4) if official else 0.0
        rows.append(
            {
                **{key: row[key] for key in _CANDIDATE},
                "published": published,
                "comparison": official,
                "comparison_source": source[row["election_id"]],
                "abs_diff": abs(diff),
                "pct_diff": percent,
            }
        )
        too_far = not official or abs(percent) > MAX_PERCENT
        if too_far and abs(diff) > contest_total * MAX_SHARE_OF_CONTEST:
            problems.append(
                f"{row['election_id']} {row['contest_id']} {row['candidate']}: "
                f"precincts {published:,}, official {official:,} ({percent:+.2f}%)"
            )
    write_json(paths.publish / "reconciliation.json", {"rows": rows})
    return problems


def _county_gaps(precinct: pd.DataFrame, county: pd.DataFrame) -> list[str]:
    keys = [*_CONTEST, "county_id"]
    sides = _side_by_side(precinct, county, [*keys, "candidate"])
    gaps = (sides["published"] - sides["comparison"]).abs()
    limits = sides.groupby(keys)["comparison"].transform("sum") * MAX_SHARE_OF_COUNTY
    return [
        f"{row.election_id} {row.contest_id} {row.candidate} in {row.county_id}: "
        f"precincts {row.published:,}, county {row.comparison:,}"
        for row in sides[gaps > limits.clip(lower=MIN_COUNTY_GAP)].itertuples()
    ]


def _units_off_the_map(precinct: pd.DataFrame, shapes: dict[str, set[str]]) -> list[str]:
    totals = precinct.groupby(["vintage", "unit_id"])["votes"].sum()
    return [
        f"{unit} has {votes:,} votes but is not in the {vintage} map"
        for vintage, unit, votes in totals.reset_index().itertuples(index=False)
        if votes and unit not in shapes[vintage]
    ]


def _coverage(results: pd.DataFrame, shapes: dict[str, set[str]]) -> list[dict[str, Any]]:
    counts = (
        results.assign(vintage=results["vintage"].fillna("counties"))
        .groupby([*_CONTEST, "geography", "vintage"])["unit_id"]
        .nunique()
    )
    rows = counts.reset_index().itertuples(index=False)
    return [
        {
            "election_id": election,
            "contest_id": contest,
            "geography": geography,
            "units_with_results": int(count),
            "units_in_geometry": len(shapes[vintage]),
        }
        for election, contest, geography, vintage, count in rows
    ]
