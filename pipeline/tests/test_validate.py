import json
from pathlib import Path
from typing import Any

import pytest
from builders import A16, A24, B16, BAKER, DEFAULT_ROWS, G2016, G2024, NEW, Row, write_build

from orvotes.errors import StageError
from orvotes.paths import Paths
from orvotes.validate import validate_all


def check(tmp_path: Path, rows: list[Row]) -> dict[tuple[str, str], Any]:
    paths = Paths.under(tmp_path)
    write_build(paths, rows)
    validate_all(paths)
    data = json.loads((paths.publish / "reconciliation.json").read_text())["rows"]
    return {(r["election_id"], r["candidate"]): r for r in data}


def fails(tmp_path: Path, rows: list[Row], message: str) -> None:
    with pytest.raises(StageError, match=message) as error:
        check(tmp_path, rows)
    assert error.value.exit_code == 6
    assert (tmp_path / "publish/reconciliation.json").exists()


def changed(unit: str, name: str, votes: int) -> list[Row]:
    return [(*r[:5], votes) if (r[2], r[3]) == (unit, name) else r for r in DEFAULT_ROWS]


def test_precincts_are_listed_beside_the_state(tmp_path: Path) -> None:
    rows = check(tmp_path, DEFAULT_ROWS)
    assert rows[G2016.id, "Donald J. Trump"] == {
        "election_id": G2016.id,
        "contest_id": "president",
        "candidate": "Donald J. Trump",
        "published": 700,
        "comparison": 700,
        "comparison_source": "S1",
        "abs_diff": 0,
        "pct_diff": 0.0,
    }
    assert {election for election, _ in rows} == {G2016.id, G2024.id}


def test_everyone_the_2024_map_joins_is_compared_together(tmp_path: Path) -> None:
    rows = check(tmp_path, DEFAULT_ROWS)
    rest = rows[G2024.id, "All other candidates"]
    assert (rest["published"], rest["comparison"]) == (7, 7)
    assert (G2024.id, "Jill Stein") not in rows


def test_a_statewide_gap_over_half_a_percent_fails(tmp_path: Path) -> None:
    fails(tmp_path, changed(A16, "Donald J. Trump", 594), r"Trump: precincts 694, official 700")


def test_a_small_gap_passes(tmp_path: Path) -> None:
    rows = check(tmp_path, changed(A16, "Donald J. Trump", 598))
    assert rows[G2016.id, "Donald J. Trump"]["pct_diff"] == -0.2857


def test_a_large_gap_for_a_tiny_candidate_is_listed_but_passes(tmp_path: Path) -> None:
    rows: list[Row] = [
        (G2016, "governor", unit, name, "DEM", votes)
        for name, votes, precinct in (("Al Big", 1_000_000, 1_000_000), ("Jo Small", 100, 90))
        for unit, votes in ((BAKER, votes), (A16, precinct))
    ]
    assert check(tmp_path, [*DEFAULT_ROWS, *rows])[G2016.id, "Jo Small"]["pct_diff"] == -10.0


def test_a_candidate_with_no_official_votes_fails(tmp_path: Path) -> None:
    extra: Row = (G2016, "president", A16, "Al Extra", "GRN", 30)
    fails(tmp_path, [*DEFAULT_ROWS, extra], "Al Extra: precincts 30, official 0")


def test_votes_in_the_wrong_county_fail_even_when_the_state_adds_up(tmp_path: Path) -> None:
    benton = f"{B16[:-9]}41003-002"
    rows = [(*r[:2], benton, *r[3:]) if r[2] == B16 else r for r in DEFAULT_ROWS]
    fails(tmp_path, rows, "Trump in 41001: precincts 600, county 700")


def test_a_unit_missing_from_the_map_fails_only_with_votes(tmp_path: Path) -> None:
    lost = f"{NEW}:41001-999"
    empty: Row = (G2024, "president", lost, "Donald J. Trump", "REP", 0)
    check(tmp_path / "a", [*DEFAULT_ROWS, empty])
    fails(tmp_path / "b", [*DEFAULT_ROWS, (*empty[:5], 1)], "41001-999 has 1 votes")


def test_coverage(tmp_path: Path) -> None:
    check(tmp_path, DEFAULT_ROWS)
    data = json.loads((tmp_path / "publish/coverage.json").read_text())["rows"]
    counts = {
        (r["election_id"], r["geography"]): (r["units_with_results"], r["units_in_geometry"])
        for r in data
    }
    assert counts[G2016.id, "precinct"] == (2, 2)
    assert counts[G2016.id, "county"] == (1, 2)
    assert A24.startswith(NEW) and counts[G2024.id, "precinct"] == (1, 2)
