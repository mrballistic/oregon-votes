"""Write the files the web application reads."""

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from orvotes.allocate import index_votes
from orvotes.jsonfile import write_json
from orvotes.lookups import load_yaml, office_of, offices
from orvotes.paths import Paths
from orvotes.plans import load_plans, seats

# The state's own county returns, which are complete by definition.
STATE_SOURCES = {"S1"}


def publish_all(paths: Paths) -> None:
    for name in ("results", "series"):
        shutil.rmtree(paths.publish / name, ignore_errors=True)
    results = pd.read_parquet(paths.build / "results.parquet")
    _write_results(paths, results)
    _write_series(paths, index_votes(results))
    write_json(paths.publish / "manifest.json", _manifest(paths, results))


def _write_results(paths: Paths, results: pd.DataFrame) -> None:
    omitted = pd.read_parquet(paths.build / "omitted.parquet")
    missing = {
        (election, contest): int(votes)
        for election, contest, votes in omitted.itertuples(index=False)
    }
    names = _precinct_names(paths, results)
    columns = ["unit_id", "candidate", "party", "votes", "source_id"]
    groups = results.groupby(["election_id", "contest_id", "geography"])[columns]
    for (election, contest, geography), rows in groups:
        table = rows.pivot_table(
            index="unit_id", columns=["candidate", "party"], values="votes", aggfunc="sum"
        )
        totals = table.sum().sort_values(ascending=False, kind="stable")
        table = table[totals.index].fillna(0).astype(int)
        sources = sorted(rows["source_id"].unique())
        data = {
            "election_id": election,
            "contest_id": contest,
            "geography": geography,
            "candidates": [{"name": name, "party": party} for name, party in totals.index],
            "statewide": [int(v) for v in totals],
            "units": list(table.index),
            "votes": table.to_numpy().tolist(),
            "sources": sources,
            "omitted_votes": 0
            if STATE_SOURCES.issuperset(sources)
            else missing.get((str(election), str(contest))),
        }
        if geography == "precinct":
            data["names"] = [names[unit] for unit in table.index]
        folder = paths.publish / "results" / str(election) / str(contest)
        write_json(folder / f"{geography}.json", data)


def _write_series(paths: Paths, votes: pd.DataFrame) -> None:
    """Each county's votes over time. Precinct lines change too often to follow one precinct."""
    county = votes[votes["geography"] == "county"]
    for office, found in county.groupby("contest_id"):
        _write_office_series(paths.publish / "series" / "county" / str(office), found)


def _write_office_series(folder: Path, rows: pd.DataFrame) -> None:
    elections = sorted(rows["election_id"].unique())
    for county, found in rows.groupby("unit_id"):
        parties = _party_order(found)
        table = found.pivot_table(
            index="election_id", columns="party", values="votes", aggfunc="sum"
        )
        table = table[parties].fillna(0).astype(int)
        values = dict(zip(table.index, table.to_numpy().tolist(), strict=True))
        data = {
            "elections": [{"id": e, "date": e[:10]} for e in elections],
            "parties": parties,
            "units": {county: [values.get(e) for e in elections]},
        }
        write_json(folder / f"{county}.json", data)


def _precinct_names(paths: Paths, results: pd.DataFrame) -> dict[str, str]:
    names: dict[str, str] = {}
    for vintage in results["vintage"].dropna().unique():
        units = pd.read_parquet(
            paths.build / "geo" / f"{vintage}.parquet", columns=["unit_id", "name"]
        )
        names |= dict(zip(units["unit_id"], units["name"], strict=True))
    return names


def _party_order(rows: pd.DataFrame) -> list[str]:
    totals = rows.groupby("party")["votes"].sum()
    others = sorted((p for p in totals.index if p not in ("DEM", "REP")), key=lambda p: -totals[p])
    return [p for p in ("DEM", "REP") if p in totals.index] + others


def _manifest(paths: Paths, results: pd.DataFrame) -> dict[str, Any]:
    elections = _elections(results)
    return {
        "build_date": datetime.now(UTC).isoformat(timespec="seconds"),
        "schema_version": 1,
        "sources": _sources(paths),
        "elections": elections,
        "vintages": _vintages(elections),
        "plans": _plans({e["id"] for e in elections}),
    }


def _elections(results: pd.DataFrame) -> list[dict[str, Any]]:
    keys = ["election_id", "contest_id", "office", "district", "geography"]
    contests = results[keys].drop_duplicates()
    order = {code: i for i, code in enumerate(offices())}
    facts = results.drop_duplicates("election_id").set_index("election_id")
    vintages = results.dropna(subset="vintage").drop_duplicates("election_id")
    vintage_of = dict(zip(vintages["election_id"], vintages["vintage"], strict=True))
    summaries = []
    for election, rows in contests.groupby("election_id"):
        found: dict[str, dict[str, Any]] = {}
        for _, contest, office, district, geography in rows.itertuples(index=False):
            info = offices()[office]
            entry = found.setdefault(
                contest,
                {
                    "id": contest,
                    "name": contest_name(contest),
                    "group": info.group,
                    "district": None if pd.isna(district) else int(district),
                    "index": info.index,
                    "geographies": [],
                    "_order": (order[office], 0 if pd.isna(district) else int(district)),
                },
            )
            entry["geographies"] = sorted({*entry["geographies"], geography})
        ordered = sorted(found.values(), key=lambda c: c.pop("_order"))
        fact = facts.loc[str(election)]
        summaries.append(
            {
                "id": election,
                "date": fact["election_date"],
                "type": fact["election_type"],
                "primary_party": None if pd.isna(fact["primary_party"]) else fact["primary_party"],
                "geographies": sorted(rows["geography"].unique()),
                "vintage": vintage_of.get(election),
                "contests": ordered,
                "missing_districts": _missing_districts(fact, rows),
            }
        )
    return summaries


def _missing_districts(election: Any, rows: pd.DataFrame) -> list[int]:
    """US House districts with no results in any source, usually uncontested races."""
    if election["election_type"] != "general":
        return []
    count = seats("congress", int(election["election_date"][:4]))
    found = set(rows["contest_id"])
    return [n for n in range(1, count + 1) if f"us-house-{n}" not in found]


def contest_name(contest_id: str) -> str:
    office, district = office_of(contest_id)
    return office.name if district is None else f"{office.name}, District {district}"


def _vintages(elections: list[dict[str, Any]]) -> list[dict[str, str]]:
    by_vintage: dict[str, list[str]] = {}
    for election in elections:
        if election["vintage"]:
            by_vintage.setdefault(election["vintage"], []).append(election["id"])
    return [
        {
            "id": vintage,
            "pmtiles": f"geo/{vintage}.pmtiles",
            "first_election": ids[0],
            "last_election": ids[-1],
        }
        for vintage, ids in by_vintage.items()
    ]


def _plans(elections: set[str]) -> list[dict[str, Any]]:
    return [
        {
            "id": plan.id,
            "chamber": plan.chamber,
            "districts": plan.districts,
            "first_year": plan.first_year,
            "last_year": plan.last_year,
            "elections": [e for e in plan.elections if e in elections],
            "has_geometry": True,
            "pmtiles": f"geo/plan_{plan.id}.pmtiles",
        }
        for plan in load_plans()
    ]


def _sources(paths: Paths) -> list[dict[str, str]]:
    path = paths.raw / "_manifest.json"
    downloads = json.loads(path.read_text()) if path.exists() else {}
    retrieved: dict[str, str] = {}
    for key, entry in downloads.items():
        source = key.split("/")[0]
        retrieved[source] = max(retrieved.get(source, ""), entry["retrieved"][:10])
    return [
        {"id": source, **info, "retrieved": retrieved.get(source, "")}
        for source, info in load_yaml("source_info.yaml").items()
    ]
