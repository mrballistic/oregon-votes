"""Read source shapefiles into one shape: equal-area, with the keys the results use."""

import re
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely
from shapely.geometry.base import BaseGeometry

from orvotes.errors import StageError
from orvotes.lookups import all_counties
from orvotes.paths import Paths
from orvotes.plans import Plan
from orvotes.precincts import AREA_CRS, PrecinctMap, read_precincts, read_shapefile

MAX_AREA_LOSS = 0.001
OREGON = "41"
# No Oregon county boundary has moved noticeably since before the first election we publish.
COUNTY_START_DATE = "1992-01-01"
# The census gives open water and unassigned land the number ZZ or ZZZ.
_UNASSIGNED = r"Z+"


def repair(gdf: gpd.GeoDataFrame, layer: str) -> gpd.GeoDataFrame:
    """Fix invalid polygons; fail when that changes the layer's area noticeably."""
    invalid = ~gdf.is_valid
    if not invalid.any():
        return gdf
    before = float(gdf.area.sum())
    fixed = gdf.copy()
    fixed.loc[invalid, "geometry"] = [
        _polygons_only(shapely.make_valid(shape)) for shape in gdf.geometry[invalid]
    ]
    after = float(fixed.area.sum())
    if after < before * (1 - MAX_AREA_LOSS):
        raise StageError(
            5, f"{layer}: repairing polygons lost {1 - after / before:.2%} of the area"
        )
    return fixed


def _polygons_only(shape: BaseGeometry) -> BaseGeometry:
    parts = shapely.get_parts(shape)
    return shapely.union_all([p for p in parts if p.geom_type in ("Polygon", "MultiPolygon")])


def load_precincts(paths: Paths, item: PrecinctMap) -> gpd.GeoDataFrame:
    units = read_precincts(paths, item)[["unit_id", "county_id", "name", "geometry"]]
    return repair(units.to_crs(AREA_CRS), item.vintage)


def load_counties(paths: Paths) -> gpd.GeoDataFrame:
    raw = read_shapefile(paths.raw / "S6" / "counties.zip", where=f"STATEFP = '{OREGON}'")
    if set(raw["GEOID"]) != set(all_counties()):
        raise StageError(5, "counties.zip does not have Oregon's 36 counties")
    counties = gpd.GeoDataFrame(
        {
            "county_id": raw["GEOID"],
            "name": raw["GEOID"].map(all_counties()),
            "start_date": COUNTY_START_DATE,
            "end_date": "9999-12-31",
        },
        geometry=raw.geometry,
        crs=raw.crs,
    )
    return repair(counties.to_crs(AREA_CRS), "counties").sort_values("county_id", ignore_index=True)


def load_land(paths: Paths) -> BaseGeometry:
    states = read_shapefile(paths.raw / "S6" / "states.zip", where=f"STATEFP = '{OREGON}'")
    land: BaseGeometry = states.to_crs(AREA_CRS).union_all()
    return land


def load_plan(paths: Paths, plan: Plan) -> gpd.GeoDataFrame:
    file: Path = paths.raw / plan.source / f"{plan.id}.zip"
    if plan.source == "S4":
        raw = read_shapefile(file, where="STATENAME = 'Oregon'")
        number = raw["DISTRICT"].astype(str)
    else:
        raw = read_shapefile(file)
        raw = raw[raw[_column(raw, r"STATEFP\d*", plan.id)] == OREGON]
        number = raw[_column(raw, r"(SLD[UL]ST|CD\d+(FP)?)\d*", plan.id)].astype(str)
    kept = ~number.str.fullmatch(_UNASSIGNED)
    gdf = gpd.GeoDataFrame(
        {"plan_id": plan.id, "district": pd.to_numeric(number[kept]).astype(int)},
        geometry=raw.geometry[kept],
        crs=raw.crs,
    )
    gdf = repair(gdf.to_crs(AREA_CRS), plan.id).sort_values("district", ignore_index=True)
    if list(gdf["district"]) != list(range(1, plan.districts + 1)):
        raise StageError(5, f"{plan.id}: expected districts 1 to {plan.districts}")
    return gdf


def _column(raw: gpd.GeoDataFrame, pattern: str, layer: str) -> str:
    """The census adds the year to these names in some files: SLDUST, SLDUST10, CD115FP."""
    found = [str(c) for c in raw.columns if re.fullmatch(pattern, c)]
    if len(found) != 1:
        raise StageError(5, f"{layer}: expected one {pattern} column, found {found}")
    return found[0]


def load_places(paths: Paths, names: list[str]) -> list[dict[str, str | float]]:
    table = pd.read_csv(paths.raw / "S7" / "places.txt", sep="\t", dtype=str)
    table.columns = table.columns.str.strip()
    cities = table[table["NAME"].str.endswith(" city")]
    by_name = cities.assign(NAME=cities["NAME"].str.removesuffix(" city")).set_index("NAME")
    if missing := [name for name in names if name not in by_name.index]:
        raise StageError(5, f"Gazetteer has no city named {', '.join(missing)}")
    return [
        {
            "name": name,
            "lat": float(str(by_name.loc[name, "INTPTLAT"])),
            "lon": float(str(by_name.loc[name, "INTPTLONG"])),
        }
        for name in names
    ]
