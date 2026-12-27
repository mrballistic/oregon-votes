import gzip
from pathlib import Path

import geopandas as gpd
import pytest
from builders import write_shapefile
from shapely.geometry import box

from orvotes.elections import Election
from orvotes.errors import StageError
from orvotes.normalize.ballots import Ballot, Candidate, Contest
from orvotes.normalize.precinct_votes import read_votes
from orvotes.paths import Paths
from orvotes.precincts import PrecinctMap, precinct_label, precinct_title, read_precincts

VEST = PrecinctMap("prec2016", "2016-11-08_general", "S2", "or_2016.zip")
NYT = PrecinctMap("prec2024", "2024-11-05_general", "S3", "or_2024.geojson.gz")
SHAPES = [box(-120, 44, -119, 45), box(-119, 44, -118, 45)]
BALLOT: Ballot = {
    "president": Contest(
        Election("2016-11-08", "general"),
        "president",
        (Candidate("Hillary Clinton", "DEM"), Candidate("Donald J. Trump", "REP")),
    )
}


@pytest.mark.parametrize(
    ("county", "code", "name", "label"),
    [
        ("Wheeler", "33", "Wheeler 33", "33"),
        ("Baker", "001", "PRECINCT 1", "PRECINCT 1".capitalize()),
        ("Lane", "0101", None, "0101"),
        ("Coos", "7", "N/A", "7"),
        ("Yamhill", "12", "MCMINNVILLE NE", "12 McMinnville NE"),
        ("Linn", "3", "O'NEIL  RURAL", "3 O'neil Rural"),
    ],
)
def test_labels(county: str, code: str, name: str | None, label: str) -> None:
    assert precinct_label(county, code, name) == label


@pytest.mark.parametrize(
    ("label", "title"),
    [
        ("33 Wheeler", "Precinct 33 Wheeler"),
        ("Precinct 014", "Precinct 014"),
        ("Troy #12", "Troy #12 precinct"),
    ],
)
def test_titles(label: str, title: str) -> None:
    assert precinct_title(label) == title


def vest(tmp_path: Path, **columns: list[object]) -> Paths:
    data = {
        "COUNTY": ["Baker", "Hood River"],
        "PRECINCT": ["1", "2"],
        "NAME": ["North", "South"],
        "G16PREDCLI": [10, 20],
        "G16PRERTRU": [30, 5],
        "G16PREOWRI": [1, 0],
        **columns,
    }
    paths = Paths.under(tmp_path)
    write_shapefile(paths.raw / "S2/or_2016.zip", gpd.GeoDataFrame(data, geometry=SHAPES, crs=4326))
    return paths


def test_vest_units_and_votes(tmp_path: Path) -> None:
    paths = vest(tmp_path)
    units = read_precincts(paths, VEST)
    assert list(units["unit_id"]) == ["prec2016:41001-1", "prec2016:41027-2"]
    assert list(units["name"]) == [
        "Precinct 1 North, Baker County",
        "Precinct 2 South, Hood River County",
    ]
    rows = read_votes(paths, VEST, BALLOT)
    votes = {(r.county_id, r.candidate, r.party): r.votes for r in rows.itertuples()}
    assert votes == {
        ("41001", "Hillary Clinton", "DEM"): 10,
        ("41027", "Hillary Clinton", "DEM"): 20,
        ("41001", "Donald J. Trump", "REP"): 30,
        ("41027", "Donald J. Trump", "REP"): 5,
        ("41001", "Write-In", "WRI"): 1,
        ("41027", "Write-In", "WRI"): 0,
    }
    assert set(rows["geography"]) == {"precinct"} and set(rows["source_id"]) == {"S2"}


@pytest.mark.parametrize(
    "columns",
    [
        {"COUNTY": ["Baker", "Atlantis"]},
        {"COUNTY": ["Baker", "Baker"], "PRECINCT": ["1", "1"]},
        {"G16PRELJOH": [1, 1]},  # not on the ballot
        {"G16SOSDAVA": [1, 1]},  # a race that is not on the ballot
    ],
)
def test_a_map_that_does_not_fit_the_ballot_exits_4(
    tmp_path: Path, columns: dict[str, list[object]]
) -> None:
    with pytest.raises(StageError) as error:
        read_votes(vest(tmp_path, **columns), VEST, BALLOT)
    assert error.value.exit_code == 4


def nyt(tmp_path: Path, total: int) -> Paths:
    data = {
        "GEOID": ["41001-0001", "41027-A 2"],
        "votes_dem": [10, 20],
        "votes_rep": [30, 5],
        "votes_total": [44, total],
    }
    paths = Paths.under(tmp_path)
    (paths.raw / "S3").mkdir(parents=True)
    text = gpd.GeoDataFrame(data, geometry=SHAPES, crs=4326).to_json()
    (paths.raw / "S3/or_2024.geojson.gz").write_bytes(gzip.compress(text.encode()))
    return paths


def test_the_2024_map_counts_the_rest_together(tmp_path: Path) -> None:
    rows = read_votes(nyt(tmp_path, 26), NYT, BALLOT)
    rest = rows[rows["party"] == "OTH"]
    assert dict(zip(rest["unit_id"], rest["votes"], strict=True)) == {
        "prec2024:41001-0001": 4,
        "prec2024:41027-A 2": 1,
    }
    assert set(rest["candidate"]) == {"All other candidates"}


def test_parts_larger_than_the_total_exit_4(tmp_path: Path) -> None:
    with pytest.raises(StageError, match="more than its total"):
        read_votes(nyt(tmp_path, 24), NYT, BALLOT)
