"""Generate a small synthetic dataset in the same formats as the real sources.

All 36 counties, as squares in roughly the right places, with four precincts each. Seven
general elections and one primary. Votes are random with a fixed seed and mean nothing.
"""

import gzip
import itertools
import random
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import geopandas as gpd
import yaml
from shapely.geometry import Polygon, box

from orvotes.lookups import county_fips, load_yaml, office_of
from orvotes.paths import Paths
from orvotes.plans import load_plans
from orvotes.precincts import MAPS, PrecinctMap

SEED = 1859
WEST, SOUTH, EAST, NORTH = -124.5, 42.0, -116.5, 46.2
LAYOUT = (  # north to south, west to east
    "Clatsop, Columbia, Washington, Multnomah, Hood River, Wasco, Gilliam, Morrow, Umatilla",
    "Tillamook, Yamhill, Polk, Clackamas, Marion, Sherman, Wheeler, Union, Wallowa",
    "Lincoln, Benton, Linn, Jefferson, Crook, Deschutes, Grant, Baker, Harney",
    "Coos, Curry, Douglas, Lane, Josephine, Jackson, Klamath, Lake, Malheur",
)
CITIES = {"Multnomah": 0.2, "Washington": 0.36, "Lane": 0.38, "Benton": 0.3}  # Republican share
GRIDS = {"prec2016": (2, 2), "prec2018": (4, 1), "prec2020": (1, 4), "prec2024": (2, 2)}
DISTRICT_GRIDS = {5: (5, 1), 6: (3, 2), 30: (6, 5), 60: (10, 6)}  # columns, rows

BALLOTS = {
    "1992-11-03_general": {
        "president": ["Ann Alvarez | DEM", "Bill Boone | REP", "Zed Zane | IND"],
    },
    "1996-11-05_general": {
        "president": ["Carl Cole | DEM", "Dora Dunn | REP"],
        "us-senate": ["Eva Ellis | DEM", "Fred O'Dell | REP"],
    },
    "2012-11-06_general": {
        "president": ["Ida Ibarra | DEM", "Jack Jones | REP"],
        "us-house-2": ["Kay King | DEM", "Lou Lane | REP"],
    },
    "2016-11-08_general": {
        "president": ["Gina Garza | DEM", "Hal Hill | REP", "Zoe Zuber | LIB"],
        "us-senate": ["Ira Irwin | DEM", "Jan Joyce | REP"],
    },
    "2018-11-06_general": {"governor": ["Kim Kerr | DEM", "Leo Lopez | REP"]},
    "2020-05-19_primary": {
        "president DEM": ["Mia Moore", "Tom Quinn", "Sue Reyes"],
    },
    "2020-11-03_general": {
        "president": ["Mia Moore | DEM", "Ned Nash | REP"],
        "us-senate": ["Olga Ortiz | DEM", "Pete Park | REP"],
    },
    "2024-11-05_general": {
        "president": ["Uma Underwood | DEM", "Vic Vance | REP", "Wes Webb | LIB"],
    },
}
COLUMNS = {"president": "PRE", "us-senate": "USS", "governor": "GOV"}

Votes = dict[tuple[str, str], list[int]]  # (county, precinct) to votes, write-ins last


def generate(raw: Path) -> None:
    rng = random.Random(SEED)
    _write_shapes(raw)
    _write_places(raw)
    (raw / "transcribed").mkdir(parents=True, exist_ok=True)
    (raw / "ballots.yaml").write_text(yaml.safe_dump(BALLOTS, sort_keys=False), encoding="utf-8")
    maps = {item.election: item for item in MAPS}
    for election, contests in BALLOTS.items():
        item = maps.get(election)
        cells = _precincts(GRIDS[item.vintage if item else "prec2016"])
        votes = {key: _votes(rng, key, names, list(cells)) for key, names in contests.items()}
        (raw / "transcribed" / f"{election}.txt").write_text(_abstract(votes), encoding="utf-8")
        if item:
            _write_precincts(raw, item, contests, votes, cells)


def _counties() -> dict[str, Polygon]:
    rows = [row.split(", ") for row in LAYOUT]
    cells = _grid(len(rows[0]), len(rows))
    names = itertools.chain.from_iterable(reversed(rows))
    return dict(zip(names, cells, strict=True))


def _grid(
    columns: int,
    rows: int,
    bounds: tuple[float, float, float, float] = (WEST, SOUTH, EAST, NORTH),
    shift: float = 0,
) -> list[Polygon]:
    """Equal cells from the southwest, row by row; `shift` moves the inner upright edges."""
    west, south, east, north = bounds
    xs = [
        west + (east - west) * i / columns + (shift if 0 < i < columns else 0)
        for i in range(columns + 1)
    ]
    ys = [south + (north - south) * i / rows for i in range(rows + 1)]
    return [box(a, c, b, d) for c, d in itertools.pairwise(ys) for a, b in itertools.pairwise(xs)]


def _precincts(grid: tuple[int, int]) -> dict[tuple[str, str], Polygon]:
    return {
        (county, f"{number:03d}"): cell
        for county, shape in _counties().items()
        for number, cell in enumerate(_grid(*grid, bounds=shape.bounds), start=1)
    }


def _votes(rng: random.Random, key: str, listed: list[str], units: list[tuple[str, str]]) -> Votes:
    votes: Votes = {}
    parties = [name.partition(" | ")[2] for name in listed]
    _, district = office_of(key.split(" ")[0])
    east = {name for row in LAYOUT for name in row.split(", ")[5:]}
    for county, precinct in units:
        if district and county not in east:
            continue
        turnout = rng.randint(30, 300) if county in east else rng.randint(1500, 6000)
        shares = [rng.uniform(0.2, 1) for _ in listed]
        if "REP" in parties:
            lean = CITIES.get(county, 0.7 if county in east else 0.52)
            republican = min(0.95, max(0.05, rng.gauss(lean, 0.08)))
            shares = [1 - republican, republican, *[0.03] * (len(listed) - 2)]
        counts = [round(turnout * share / sum(shares)) for share in shares]
        votes[county, precinct] = [*counts, rng.randint(0, 5)]
    return votes


def _abstract(contests: dict[str, Votes]) -> str:
    lines = ["# Synthetic"]
    for key, votes in contests.items():
        counties = {
            county: [sum(c) for c in zip(*(v for _, v in rows), strict=True)]
            for county, rows in itertools.groupby(votes.items(), key=lambda item: item[0][0])
        }
        total = [sum(column) for column in zip(*counties.values(), strict=True)]
        lines.append(f"\n== {key}")
        for name, row in {**counties, "TOTAL": total}.items():
            lines.append(f"{name} " + " ".join(f"{n:,}" for n in row))
    return "\n".join(lines) + "\n"


def _write_precincts(
    raw: Path,
    item: PrecinctMap,
    contests: dict[str, list[str]],
    votes: dict[str, Votes],
    cells: dict[tuple[str, str], Polygon],
) -> None:
    shapes = list(cells.values())
    if item.source_id == "S3":
        rows = list(votes["president"].values())
        table: dict[str, list[Any]] = {
            "GEOID": [f"{county_fips(county)}-{code}" for county, code in cells],
            "votes_dem": [row[0] for row in rows],
            "votes_rep": [row[1] for row in rows],
            "votes_total": [sum(row) for row in rows],
        }
        text = gpd.GeoDataFrame(table, geometry=shapes, crs=4326).to_json()
        target = raw / item.source_id / item.file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(gzip.compress(text.encode(), mtime=0))
        return
    columns: dict[str, list[Any]] = {
        "COUNTY": [county for county, _ in cells],
        "PRECINCT": [code for _, code in cells],
        "NAME": [f"Precinct {code}" for _, code in cells],
    }
    for contest, listed in contests.items():
        prefix = f"G{item.election[2:4]}{COLUMNS[contest]}"
        for i, name in enumerate([*listed, None]):
            full, _, party = (name or "").partition(" | ")
            suffix = f"{party[0]}{full.split()[-1][:3].upper()}" if name else "OWRI"
            columns[prefix + suffix] = [row[i] for row in votes[contest].values()]
    _write_shapefile(raw / item.source_id / item.file, columns, shapes)


def _write_shapes(raw: Path) -> None:
    counties = _counties()
    codes = [county_fips(name) for name in counties]
    table: dict[str, list[Any]] = {"STATEFP": ["41"] * len(codes), "GEOID": codes}
    _write_shapefile(raw / "S6" / "counties.zip", table, list(counties.values()))
    outline = [box(WEST, SOUTH, EAST, NORTH)]
    _write_shapefile(raw / "S6" / "states.zip", {"STATEFP": ["41"]}, outline)
    for index, plan in enumerate(load_plans()):
        shapes = _grid(*DISTRICT_GRIDS[plan.districts], shift=(index % 4) * 0.08)
        numbers = range(1, len(shapes) + 1)
        if plan.source == "S4":
            columns = {"STATENAME": ["Oregon"] * len(shapes), "DISTRICT": list(numbers)}
        else:
            field, width = {"C": ("CD118FP", 2), "S": ("SLDUST", 3), "H": ("SLDLST", 3)}[plan.id[0]]
            columns = {
                "STATEFP": ["41"] * len(shapes),
                field: [f"{n:0{width}d}" for n in numbers],
            }
        _write_shapefile(raw / plan.source / f"{plan.id}.zip", columns, shapes)


def _write_shapefile(target: Path, columns: dict[str, list[Any]], shapes: list[Polygon]) -> None:
    with TemporaryDirectory() as folder:
        gdf = gpd.GeoDataFrame(columns, geometry=shapes, crs=4269)
        gdf.to_file(Path(folder) / f"{target.stem}.shp")
        files = {p.name: p.read_bytes() for p in sorted(Path(folder).iterdir())}
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)


def _write_places(raw: Path) -> None:
    columns = "USPS GEOID ANSICODE NAME LSAD FUNCSTAT ALAND AWATER ALAND_SQMI AWATER_SQMI"
    lines = ["\t".join([*columns.split(), "INTPTLAT", "INTPTLONG"])]
    for i, name in enumerate(load_yaml("places.yaml")):
        lat, lon = 42.3 + i % 6 * 0.7, -124 + i % 7 * 1.15
        lines.append(f"OR\t{i}\t{i}\t{name} city\t25\tA\t1\t1\t1\t1\t{lat:.4f}\t{lon:.4f}")
    folder = raw / "S7"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "places.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    generate(Paths.fixtures().raw)
