import gzip
from pathlib import Path

import geopandas as gpd
import mapbox_vector_tile
import pytest
from builders import write_shapefile
from pmtiles.reader import MmapSource, Reader
from shapely.geometry import Point, Polygon, box

from orvotes.errors import StageError
from orvotes.geo.layers import load_counties, load_places, load_plan, repair
from orvotes.geo.tiles import write_tiles
from orvotes.lookups import all_counties
from orvotes.paths import Paths
from orvotes.plans import Plan, load_plans
from orvotes.precincts import AREA_CRS

X, Y = -2_000_000, 2_500_000  # a point inside Oregon in EPSG:5070


def square(col: int, row: int = 0, size: int = 10_000) -> Polygon:
    return box(X + col * size, Y + row * size, X + (col + 1) * size, Y + (row + 1) * size)


def frame(shapes: list[Polygon], **columns: list[object]) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(columns, geometry=shapes, crs=AREA_CRS)


def test_counties_must_be_all_of_oregons(tmp_path: Path) -> None:
    paths = Paths.under(tmp_path)
    codes = [*all_counties(), "53001"]
    shapes = [square(i) for i in range(37)]
    states = [code[:2] for code in codes]
    write_shapefile(paths.raw / "S6/counties.zip", frame(shapes, STATEFP=states, GEOID=codes))
    counties = load_counties(paths)
    assert list(counties["county_id"]) == list(all_counties())
    assert counties.loc[0, "name"] == "Baker"
    write_shapefile(
        tmp_path / "2/raw/S6/counties.zip",
        frame(shapes[:35], STATEFP=states[:35], GEOID=codes[:35]),
    )
    with pytest.raises(StageError, match="36 counties"):
        load_counties(Paths.under(tmp_path / "2"))


@pytest.mark.parametrize("column", ["CD108FP", "CD118FP"])
def test_a_census_plan_keeps_oregons_districts(tmp_path: Path, column: str) -> None:
    paths = Paths.under(tmp_path)
    columns: dict[str, list[object]] = {
        "STATEFP": ["41"] * 6 + ["53"],
        column: ["05", "04", "03", "02", "01", "ZZ", "01"],
    }
    file = paths.raw / "S5/CD2002.zip"
    write_shapefile(file, frame([square(i) for i in range(7)], **columns), "inside/")
    plan = load_plan(paths, Plan("CD2002", "congress", 2002, 2010, "S5"))
    assert list(plan["district"]) == [1, 2, 3, 4, 5]
    assert plan.crs == AREA_CRS


def test_the_ucla_plan_keeps_only_oregon(tmp_path: Path) -> None:
    paths = Paths.under(tmp_path)
    states = ["Ohio", *["Oregon"] * 5]
    write_shapefile(
        paths.raw / "S4/CD1992.zip",
        frame([square(i) for i in range(6)], STATENAME=states, DISTRICT=[1, 1, 2, 3, 4, 5]),
    )
    assert len(load_plan(paths, Plan("CD1992", "congress", 1992, 2000, "S4"))) == 5


def test_a_plan_missing_a_district_exits_5(tmp_path: Path) -> None:
    paths = Paths.under(tmp_path)
    write_shapefile(paths.raw / "S5/CD2002.zip", frame([square(0)], STATEFP=["41"], CD108FP=["01"]))
    with pytest.raises(StageError, match="districts 1 to 5") as error:
        load_plan(paths, Plan("CD2002", "congress", 2002, 2010, "S5"))
    assert error.value.exit_code == 5


def test_shipped_plans() -> None:
    sizes = {p.id: p.districts for p in load_plans()}
    assert len(sizes) == 12
    assert (sizes["CD2012"], sizes["CD2022"], sizes["SD1992"], sizes["HD2022"]) == (5, 6, 30, 60)
    for chamber in ("congress", "or-senate", "or-house"):
        years = [e[:4] for p in load_plans() if p.chamber == chamber for e in p.elections]
        assert years == [str(y) for y in range(1992, 2027, 2)]


def test_repair_fixes_small_faults() -> None:
    bad = Polygon(
        [(0, 0), (1000, 0), (1000, 1000), (500, 1000), (500.01, 1001), (500, 1000), (0, 1000)]
    )
    gdf = gpd.GeoDataFrame({"a": [1]}, geometry=[bad], crs=AREA_CRS)
    fixed = repair(gdf, "test")
    assert fixed.is_valid.all()
    assert set(fixed.geom_type) <= {"Polygon", "MultiPolygon"}


def test_repair_that_loses_area_exits_5() -> None:
    ring = [(0, 0), (10, 0), (10, 10), (0, 10)]
    twice = Polygon([*ring, *ring])
    with pytest.raises(StageError, match="test") as error:
        repair(gpd.GeoDataFrame({"a": [1]}, geometry=[twice], crs=AREA_CRS), "test")
    assert error.value.exit_code == 5


def test_tiles_keep_every_feature_and_its_properties(tmp_path: Path) -> None:
    gdf = gpd.GeoDataFrame(
        {
            "unit_id": [f"v:{i}" for i in range(40)],
            "county_id": "41001",
            "name": [f"Baker {i}" for i in range(40)],
        },
        geometry=[square(i % 8, i // 8, 1000) for i in range(40)],
        crs=AREA_CRS,
    )
    target = tmp_path / "vtd_test.pmtiles"
    write_tiles(gdf, target, 5, 6)
    with target.open("rb") as file:
        reader = Reader(MmapSource(file))
        assert (reader.header()["min_zoom"], reader.header()["max_zoom"]) == (5, 6)
        lon, lat = gdf.to_crs(4326).geometry.iloc[0].centroid.coords[0]
        layer = tile_at(reader, lon, lat, 5)["vtd_test"]
    assert {f["properties"]["unit_id"] for f in layer["features"]} == set(gdf["unit_id"])
    assert set(layer["features"][0]["properties"]) == {"unit_id", "county_id", "name"}


def tile_at(reader: Reader, lon: float, lat: float, zoom: int) -> dict:  # type: ignore[type-arg]
    import math

    n = 2**zoom
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    data = reader.get(zoom, x, y)
    assert data is not None
    return mapbox_vector_tile.decode(gzip.decompress(data))  # type: ignore[no-any-return]


def test_places(tmp_path: Path) -> None:
    raw = tmp_path / "raw/S7"
    raw.mkdir(parents=True)
    columns = "USPS GEOID ANSICODE NAME LSAD FUNCSTAT ALAND AWATER ALAND_SQMI AWATER_SQMI"
    header = "\t".join([*columns.split(), "INTPTLAT", "INTPTLONG   "]) + "\n"
    (raw / "places.txt").write_text(
        header + "OR\t4105800\t1\tBend city\t25\tA\t1\t1\t1\t1\t44.0596\t-121.3   \n"
    )
    assert load_places(Paths.under(tmp_path), ["Bend"]) == [
        {"name": "Bend", "lat": 44.0596, "lon": -121.3}
    ]
    with pytest.raises(StageError, match="Nowhere"):
        load_places(Paths.under(tmp_path), ["Nowhere"])


def test_point_helper_is_inside_oregon() -> None:
    lon, lat = gpd.GeoSeries([Point(X, Y)], crs=AREA_CRS).to_crs(4326).iloc[0].coords[0]
    assert -124.6 < lon < -116.4 and 41.9 < lat < 46.3
