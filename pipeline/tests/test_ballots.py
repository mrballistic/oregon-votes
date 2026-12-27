from pathlib import Path

import pytest

from orvotes.errors import StageError
from orvotes.fetch import load_config
from orvotes.lookups import office_of
from orvotes.normalize.ballots import Candidate, load_ballots


def ballots(tmp_path: Path, text: str) -> dict[str, object]:
    (tmp_path / "ballots.yaml").write_text(text, encoding="utf-8")
    return dict(load_ballots(tmp_path))


def test_a_general_names_each_party(tmp_path: Path) -> None:
    [ballot] = ballots(tmp_path, "2020-11-03_general:\n  president: [Al Big | DEM]\n").values()
    contest = ballot["president"]  # type: ignore[index]
    assert contest.candidates == (Candidate("Al Big", "DEM"),)
    assert (contest.election.id, contest.key) == ("2020-11-03_general", "president")


def test_a_primary_takes_its_party_from_the_race(tmp_path: Path) -> None:
    [ballot] = ballots(tmp_path, "2020-05-19_primary:\n  us-house-2 REP: [Al Big]\n").values()
    contest = ballot["us-house-2 REP"]  # type: ignore[index]
    assert contest.candidates == (Candidate("Al Big", "REP"),)
    assert (contest.id, contest.key) == ("us-house-2", "us-house-2 REP")
    assert contest.election.id == "2020-05-19_primary-rep"


@pytest.mark.parametrize(
    "text",
    [
        "2020-11-03_general:\n  president: [Al Big]\n",
        "2020-11-03_general:\n  president: [Al Big | XYZ]\n",
        "2020-05-19_primary:\n  president: [Al Big]\n",
        "2020-05-19_primary:\n  president DEM: [Al Big | DEM]\n",
    ],
)
def test_a_ballot_with_a_doubtful_party_exits_4(tmp_path: Path, text: str) -> None:
    with pytest.raises(StageError) as error:
        ballots(tmp_path, text)
    assert error.value.exit_code == 4


def test_the_shipped_ballots_match_the_downloads(tmp_path: Path) -> None:
    shipped = load_ballots(tmp_path)
    abstracts = {f.file.removesuffix(".pdf") for f in load_config().urls if f.source_id == "S1"}
    assert set(shipped) == abstracts
    for ballot in shipped.values():
        for contest in ballot.values():
            office_of(contest.id)
            names = [c.name for c in contest.candidates]
            assert names and len(names) == len(set(names))
