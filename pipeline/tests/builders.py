"""Small build folders for tests of the later stages."""

import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from orvotes.elections import Election
from orvotes.models import RESULT_COLUMNS
from orvotes.paths import Paths
from orvotes.precincts import AREA_CRS, VINTAGES

G2012 = Election("2012-11-06", "general")
G2016 = Election("2016-11-08", "general")
G2024 = Election("2024-11-05", "general")

OLD, NEW = "prec2016", "prec2024"
BAKER = "41001"
A16, B16 = f"{OLD}:41001-001", f"{OLD}:41001-002"
A24, B24 = f"{NEW}:41001-001", f"{NEW}:41001-002"
THE_REST = "All other candidates"

Row = tuple[Election, str, str, str, str, int]  # election, contest, unit, name, party, votes


def result_rows(rows: list[Row]) -> pd.DataFrame:
    records = []
    for election, contest, unit, name, party, votes in rows:
        vintage, _, key = unit.rpartition(":")
        records.append(
            {
                "election_id": election.id,
                "election_date": election.date,
                "election_type": election.type,
                "primary_party": election.primary_party,
                "contest_id": contest,
                "office": contest.rstrip("-0123456789"),
                "district": None,
                "geography": "precinct" if vintage else "county",
                "county_id": key[:5],
                "unit_id": unit,
                "vintage": vintage or None,
                "candidate": name,
                "party": party,
                "votes": votes,
                "source_id": {"": "S1", OLD: "S2", NEW: "S3"}[vintage],
            }
        )
    return pd.DataFrame(records, columns=RESULT_COLUMNS).astype({"district": "Int64"})


DEFAULT_ROWS: list[Row] = [
    (G2012, "president", BAKER, "Barack Obama", "DEM", 40),
    (G2012, "president", BAKER, "Mitt Romney", "REP", 30),
    (G2016, "president", A16, "Donald J. Trump", "REP", 600),
    (G2016, "president", A16, "Hillary Clinton", "DEM", 300),
    (G2016, "president", B16, "Donald J. Trump", "REP", 100),
    (G2016, "president", BAKER, "Donald J. Trump", "REP", 700),
    (G2016, "president", BAKER, "Hillary Clinton", "DEM", 300),
    (G2024, "president", A24, "Donald J. Trump", "REP", 50),
    (G2024, "president", A24, "Kamala D. Harris", "DEM", 60),
    (G2024, "president", A24, THE_REST, "OTH", 7),
    (G2024, "president", BAKER, "Donald J. Trump", "REP", 50),
    (G2024, "president", BAKER, "Kamala D. Harris", "DEM", 60),
    (G2024, "president", BAKER, "Jill Stein", "PRG", 5),
    (G2024, "president", BAKER, "Write-In", "WRI", 2),
]


def write_build(paths: Paths, rows: list[Row] | None = None) -> None:
    geo = paths.build / "geo"
    geo.mkdir(parents=True)
    result_rows(rows or DEFAULT_ROWS).to_parquet(paths.build / "results.parquet", index=False)
    pd.DataFrame(
        {
            "election_id": [G2016.id, G2024.id],
            "contest_id": ["president"] * 2,
            "omitted_votes": [0, 4],
        }
    ).to_parquet(paths.build / "omitted.parquet", index=False)
    shapes = [box(0, 0, 1, 1), box(1, 0, 2, 1)]
    for vintage in VINTAGES:
        ids = [f"{vintage}:41001-001", f"{vintage}:41001-002"]
        gpd.GeoDataFrame(
            {"unit_id": ids, "name": ["First", "Second"]}, geometry=shapes, crs=AREA_CRS
        ).to_parquet(geo / f"{vintage}.parquet")
    gpd.GeoDataFrame(
        {"county_id": ["41001", "41003"]},
        geometry=[box(0, 0, 2, 1), box(2, 0, 3, 1)],
        crs=AREA_CRS,
    ).to_parquet(geo / "counties.parquet")


def write_shapefile(path: Path, gdf: gpd.GeoDataFrame, folder: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    parts = path.parent / f"_{path.stem}"
    parts.mkdir()
    gdf.to_file(parts / f"{path.stem}.shp")
    with zipfile.ZipFile(path, "w") as z:
        for part in parts.iterdir():
            z.write(part, f"{folder}{part.name}")
