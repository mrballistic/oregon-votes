import pickle
from pathlib import Path

import pandas as pd
import pytest
from builders import BAKER, DEFAULT_ROWS, G2016, G2024, result_rows

from orvotes.elections import Election
from orvotes.errors import StageError
from orvotes.normalize.ballots import Candidate, Contest
from orvotes.normalize.combine import normalize_all, official_totals, omitted_votes
from orvotes.normalize.rows import vote_rows
from orvotes.parallel import run_all
from orvotes.paths import Paths

HOUSE = Contest(
    Election("2022-05-17", "primary", "DEM"),
    "us-house-6",
    (Candidate("Al Big", "DEM"), Candidate("Jo None", "DEM")),
)


def test_rows_of_a_race() -> None:
    votes = {"41053": [10, 0], "41067": [0, 0]}
    rows = vote_rows(HOUSE, list(HOUSE.candidates), votes, "S1")
    # Jo None got nothing anywhere; Al Big's zero in one county is a result.
    assert [(r.unit_id, r.candidate, r.votes) for r in rows.itertuples()] == [
        ("41053", "Al Big", 10),
        ("41067", "Al Big", 0),
    ]
    first = rows.iloc[0]
    assert (first["office"], first["district"], first["geography"]) == ("us-house", 6, "county")
    assert (first["election_id"], first["primary_party"]) == ("2022-05-17_primary-dem", "DEM")


def test_omitted_votes_are_the_gap_to_the_county_total() -> None:
    results = result_rows([*DEFAULT_ROWS, (G2024, "president", BAKER, "Zed", "IND", 4)])
    official = official_totals(results)
    precinct = results[results["geography"] == "precinct"]
    omitted = omitted_votes(precinct, official).set_index("election_id")["omitted_votes"]
    assert omitted.to_dict() == {G2016.id: 0, G2024.id: 4}


def test_normalize_uses_the_datasets_own_ballots(tmp_path: Path) -> None:
    paths = Paths.under(tmp_path)
    (paths.raw / "transcribed").mkdir(parents=True)
    (paths.raw / "ballots.yaml").write_text(
        "1996-01-30_special:\n  us-senate: [Pat O'Dell | DEM]\n", encoding="utf-8"
    )
    typed = paths.raw / "transcribed/1996-01-30_special.txt"
    typed.write_text("== us-senate\nBaker 5 1\nTOTAL 5 1\n", encoding="utf-8")
    normalize_all(paths)
    results = pd.read_parquet(paths.build / "results.parquet")
    assert list(results["candidate"]) == ["Pat O’Dell", "Write-In"]
    assert list(results["election_id"].unique()) == ["1996-01-30_special"]
    typed.unlink()
    with pytest.raises(StageError, match="no votes for us-senate"):
        normalize_all(paths)


def test_errors_survive_the_trip_from_a_worker() -> None:
    error = pickle.loads(pickle.dumps(StageError(4, "bad row")))
    assert (error.exit_code, error.message, str(error)) == (4, "bad row", "bad row")


def test_run_all_keeps_the_order() -> None:
    assert run_all(pow, [(2, 3), (3, 2), (5, 1)]) == [8, 9, 5]
