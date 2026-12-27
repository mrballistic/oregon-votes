"""Precinct maps that come with their own votes: one map per November, each its own lines."""

import gzip
import re
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import geopandas as gpd
import pandas as pd

from orvotes.errors import StageError
from orvotes.lookups import all_counties, county_fips
from orvotes.paths import Paths

AREA_CRS = "EPSG:5070"  # equal area, meters


@dataclass(frozen=True)
class PrecinctMap:
    vintage: str
    election: str  # the ballot it holds votes for
    source_id: str
    file: str


MAPS = (
    PrecinctMap("prec2016", "2016-11-08_general", "S2", "or_2016.zip"),
    PrecinctMap("prec2018", "2018-11-06_general", "S2", "or_2018.zip"),
    PrecinctMap("prec2020", "2020-11-03_general", "S2", "or_2020.zip"),
    PrecinctMap("prec2024", "2024-11-05_general", "S3", "or_2024.geojson.gz"),
)
VINTAGES = tuple(m.vintage for m in MAPS)


def read_shapefile(archive: Path, where: str | None = None) -> gpd.GeoDataFrame:
    """Read the one shapefile in a zip, which may sit in a folder inside it."""
    with zipfile.ZipFile(archive) as z:
        members = [name for name in z.namelist() if name.lower().endswith(".shp")]
    if len(members) != 1:
        raise StageError(5, f"{archive.name}: expected one shapefile, found {members}")
    return gpd.read_file(f"/vsizip/{archive.resolve()}/{members[0]}", where=where)


@cache
def read_precincts(paths: Paths, item: PrecinctMap) -> gpd.GeoDataFrame:
    """A map with unit_id, county_id and full name first; every other column holds votes."""
    path = paths.raw / item.source_id / item.file
    if item.source_id == "S3":
        raw = gpd.read_file(gzip.decompress(path.read_bytes()))
        county, code = raw["GEOID"].str[:5], raw["GEOID"].str[6:]
        votes = raw[["votes_dem", "votes_rep", "votes_total"]]
        label = pd.Series(
            map(precinct_label, county.map(all_counties()), code, code, strict=True),
            index=raw.index,
        )
    else:
        raw = read_shapefile(path)
        county = raw["COUNTY"].map(county_fips)
        code = raw["PRECINCT"].astype(str).str.strip()
        label = pd.Series(
            map(precinct_label, raw["COUNTY"], code, raw["NAME"], strict=True), index=raw.index
        )
        votes = raw[[column for column in raw if re.match(r"G\d\d[A-Z]{3}", column)]]
    if unknown := sorted(set(raw.index[~county.isin(all_counties().keys())])):
        raise StageError(4, f"{item.file}: rows {unknown[:5]} are not in an Oregon county")
    units = gpd.GeoDataFrame(
        {
            "unit_id": item.vintage + ":" + county + "-" + code,
            "county_id": county,
            "name": label.map(precinct_title) + ", " + county.map(all_counties()) + " County",
            **{column: votes[column].fillna(0).astype(int) for column in votes},
        },
        geometry=raw.geometry,
        crs=raw.crs,
    )
    if units["unit_id"].duplicated().any():
        raise StageError(4, f"{item.file}: two precincts share a code")
    return units


def precinct_label(county: str, code: str, name: str | None) -> str:
    """What to call a precinct after its county: "33 Wheeler", "Precinct 05" or "4506"."""
    name = re.sub(r"\s+", " ", str(name or "")).strip()
    parts = [part for part in (code, name) if part not in ("", "N/A")]
    if len(parts) == 2 and (_key(name) in _key(code) or _key(code) in _key(name)):
        parts = [max(parts, key=len)]
    label = " ".join(parts)
    label = re.sub(rf"^{county} (?=\d)", "", label, flags=re.IGNORECASE)
    if label.isupper():
        label = re.sub(r"[A-Z]+(?:'[A-Z]+)?", _title, label)
    return label


def precinct_title(label: str) -> str:
    """A name of its own: "Precinct 33 Wheeler", "Precinct 014" or "Troy #12 precinct"."""
    if label[:1].isdigit():
        return f"Precinct {label}"
    return label if label.lower().startswith("precinct") else f"{label} precinct"


def _title(match: re.Match[str]) -> str:
    word = match[0]
    if word in ("N", "S", "E", "W", "NE", "NW", "SE", "SW", "II", "III"):
        return word
    return "Mc" + word[2:].title() if word.startswith("MC") else word.capitalize()


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower()).lstrip("0")


def precinct_maps(paths: Paths) -> Iterable[PrecinctMap]:
    return (m for m in MAPS if (paths.raw / m.source_id / m.file).exists())
