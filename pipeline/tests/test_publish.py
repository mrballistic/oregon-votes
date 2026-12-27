import json
from pathlib import Path
from typing import Any

import pytest
from builders import A16, B16, BAKER, DEFAULT_ROWS, G2012, G2016, G2024, NEW, OLD, write_build

from orvotes.elections import Election
from orvotes.errors import StageError
from orvotes.jsonfile import write_json
from orvotes.paths import Paths
from orvotes.publish import contest_name, publish_all


@pytest.fixture
def paths(tmp_path: Path) -> Paths:
    paths = Paths.under(tmp_path)
    write_build(paths)
    publish_all(paths)
    return paths


def load(paths: Paths, name: str) -> Any:
    return json.loads((paths.publish / name).read_text())


def test_precinct_result_file(paths: Paths) -> None:
    assert load(paths, f"results/{G2016.id}/president/precinct.json") == {
        "election_id": G2016.id,
        "contest_id": "president",
        "geography": "precinct",
        "candidates": [
            {"name": "Donald J. Trump", "party": "REP"},
            {"name": "Hillary Clinton", "party": "DEM"},
        ],
        "statewide": [700, 300],
        "units": [A16, B16],
        "votes": [[600, 300], [100, 0]],
        "sources": ["S2"],
        "omitted_votes": 0,
        "names": ["First", "Second"],
    }


def test_precincts_say_what_they_leave_out_and_the_state_leaves_out_nothing(paths: Paths) -> None:
    folder = f"results/{G2024.id}/president"
    county, precinct = (load(paths, f"{folder}/{g}.json") for g in ("county", "precinct"))
    assert (county["sources"], county["omitted_votes"]) == (["S1"], 0)
    assert (precinct["sources"], precinct["omitted_votes"]) == (["S3"], 4)
    assert county["statewide"] == [60, 50, 5, 2]
    assert precinct["statewide"] == [60, 50, 7]


def test_series_are_by_county(paths: Paths) -> None:
    data = load(paths, "series/county/president/41001.json")
    assert [e["id"] for e in data["elections"]] == [G2012.id, G2016.id, G2024.id]
    assert data["parties"] == ["DEM", "REP", "PRG", "WRI"]
    assert data["units"] == {BAKER: [[40, 30, 0, 0], [300, 700, 0, 0], [60, 50, 5, 2]]}
    assert not (paths.publish / "series/precinct").exists()


def test_manifest(paths: Paths) -> None:
    data = load(paths, "manifest.json")
    assert data["schema_version"] == 1
    assert [(e["id"], e["vintage"]) for e in data["elections"]] == [
        (G2012.id, None),
        (G2016.id, OLD),
        (G2024.id, NEW),
    ]
    assert data["elections"][1]["contests"] == [
        {
            "id": "president",
            "name": "President",
            "group": "President",
            "district": None,
            "index": True,
            "geographies": ["county", "precinct"],
        }
    ]
    assert data["vintages"][0] == {
        "id": OLD,
        "pmtiles": "geo/prec2016.pmtiles",
        "first_election": G2016.id,
        "last_election": G2016.id,
    }
    plans = {p["id"]: p for p in data["plans"]}
    assert len(plans) == 12
    assert plans["CD2012"]["districts"] == 5
    assert plans["CD2012"]["elections"] == [G2012.id, G2016.id]
    assert plans["CD2012"]["pmtiles"] == "geo/plan_CD2012.pmtiles"
    assert [s["id"] for s in data["sources"]] == [f"S{n}" for n in range(1, 8)]


def test_primary_and_general_together(tmp_path: Path) -> None:
    paths = Paths.under(tmp_path / "x")
    primary = Election("2012-05-15", "primary", "REP")
    write_build(paths, [*DEFAULT_ROWS, (primary, "president", BAKER, "Mitt Romney", "REP", 1)])
    publish_all(paths)
    parties = {e["id"]: e["primary_party"] for e in load(paths, "manifest.json")["elections"]}
    assert parties == {primary.id: "REP", G2012.id: None, G2016.id: None, G2024.id: None}
    assert len(load(paths, "series/county/president/41001.json")["elections"]) == 3


def test_files_from_an_earlier_run_are_removed(paths: Paths) -> None:
    stale = paths.publish / "results/1900-01-01_general/president/county.json"
    write_json(stale, {})
    publish_all(paths)
    assert not stale.exists()


def test_json_is_compact_utf8(tmp_path: Path) -> None:
    write_json(tmp_path / "a.json", {"a": [1, 2], "b": "Yañez"})
    assert (tmp_path / "a.json").read_bytes() == '{"a":[1,2],"b":"Yañez"}'.encode()


def test_oversize_file_exits_7(tmp_path: Path) -> None:
    with pytest.raises(StageError, match=r"big\.json") as error:
        write_json(tmp_path / "big.json", "x" * 1_500_001)
    assert error.value.exit_code == 7
    assert not (tmp_path / "big.json").exists()


@pytest.mark.parametrize(
    ("contest_id", "name"),
    [("president", "President"), ("us-house-6", "US Representative, District 6")],
)
def test_contest_names(contest_id: str, name: str) -> None:
    assert contest_name(contest_id) == name


def test_house_districts_without_results_are_named(tmp_path: Path) -> None:
    paths = Paths.under(tmp_path)
    rows = [(G2012, f"us-house-{n}", BAKER, "Al Big", "REP", 5) for n in (1, 2, 4)]
    write_build(paths, [*DEFAULT_ROWS, *rows])
    publish_all(paths)
    missing = {e["id"]: e["missing_districts"] for e in load(paths, "manifest.json")["elections"]}
    assert missing[G2012.id] == [3, 5]
    assert missing[G2024.id] == [1, 2, 3, 4, 5, 6]
