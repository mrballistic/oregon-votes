from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry.base import BaseGeometry

from orvotes.geo.coast import sea_within, trim
from orvotes.geo.layers import load_counties, load_land, load_places, load_plan, load_precincts
from orvotes.geo.outlines import outlines
from orvotes.geo.tiles import write_tiles
from orvotes.jsonfile import write_json
from orvotes.lookups import load_yaml
from orvotes.parallel import run_all
from orvotes.paths import Paths
from orvotes.plans import Plan, load_plans
from orvotes.precincts import MAPS, PrecinctMap

COUNTY_ZOOMS = (4, 10)
PRECINCT_ZOOMS = (5, 13)
PLAN_ZOOMS = (4, 12)
# Meters. Precinct outlines are only drawn when zoomed in.
COUNTY_TOLERANCE, PLAN_TOLERANCE, PRECINCT_TOLERANCE = 250, 100, 15


def geo_all(paths: Paths) -> None:
    """Write map tiles, shapes for the later stages and city labels."""
    (paths.build / "geo").mkdir(parents=True, exist_ok=True)
    land = load_land(paths)
    layers: list[PrecinctMap | Plan | None] = [*MAPS, *load_plans(), None]
    run_all(_build_layer, [(paths, layer, land) for layer in layers])
    places = load_places(paths, load_yaml("places.yaml"))
    write_json(paths.publish / "geo" / "places.json", places)


def _build_layer(paths: Paths, layer: PrecinctMap | Plan | None, land: BaseGeometry) -> None:
    if isinstance(layer, PrecinctMap):
        _build_precincts(paths, layer, land)
    elif isinstance(layer, Plan):
        _build_plan(paths, layer, land)
    else:
        _build_counties(paths)


def _build_counties(paths: Paths) -> None:
    counties = load_counties(paths)  # the census has already trimmed these to the shore
    _save(paths, counties, counties, "counties", COUNTY_ZOOMS)
    data = {"units": outlines(counties, "county_id", COUNTY_TOLERANCE)}
    write_json(paths.publish / "geo" / "outlines" / "counties.json", data)


def _build_precincts(paths: Paths, item: PrecinctMap, land: BaseGeometry) -> None:
    units = load_precincts(paths, item)
    results = pd.read_parquet(paths.build / "results.parquet", columns=["unit_id"])
    shown = trim(units, sea_within(units, land), voted=set(results["unit_id"]))
    _save(paths, units, shown, item.vintage, PRECINCT_ZOOMS)
    for county, rows in shown.groupby("county_id"):
        data = {"units": outlines(rows, "unit_id", PRECINCT_TOLERANCE)}
        write_json(paths.publish / "geo" / "outlines" / item.vintage / f"{county}.json", data)


def _build_plan(paths: Paths, plan: Plan, land: BaseGeometry) -> None:
    districts = load_plan(paths, plan)
    shown = trim(districts, sea_within(districts, land), voted={plan.id})
    _save(paths, districts, shown, f"plan_{plan.id}", PLAN_ZOOMS)
    named = shown.assign(
        unit_id=shown["district"].astype(str),
        name="District " + shown["district"].astype(str).str.zfill(3),
    )
    rows = outlines(named, "unit_id", PLAN_TOLERANCE)
    for row in rows:
        row["name"] = f"District {row['id']}"
    write_json(paths.publish / "geo" / "outlines" / f"plan_{plan.id}.json", {"units": rows})


def _save(
    paths: Paths,
    full: gpd.GeoDataFrame,
    shown: gpd.GeoDataFrame,
    name: str,
    zooms: tuple[int, int],
) -> None:
    """Later stages measure the full shapes; the map draws the ones trimmed to the shore."""
    full.to_parquet(paths.build / "geo" / f"{name}.parquet", index=False)
    target: Path = paths.publish / "geo" / f"{name}.pmtiles"
    write_tiles(shown, target, *zooms)
