from pathlib import Path

import pytest

from orvotes.elections import Election
from orvotes.errors import StageError
from orvotes.normalize.abstract import Votes, parse_abstract, read_transcription
from orvotes.normalize.ballots import Ballot, Candidate, Contest

GENERAL = Election("2020-11-03", "general")
BAKER, BENTON, CLACKAMAS = "41001", "41003", "41005"


def ballot(**contests: list[str]) -> Ballot:
    return {
        key.replace("_", "-"): Contest(
            GENERAL, key.replace("_", "-"), tuple(Candidate(n, "DEM") for n in names)
        )
        for key, names in contests.items()
    }


def primary(party: str, names: list[str]) -> Ballot:
    election = Election("2020-05-19", "primary", party)  # type: ignore[arg-type]
    contest = Contest(election, "governor", tuple(Candidate(n, "DEM") for n in names))
    return {contest.key: contest}


PRESIDENT = """
          November 3, 2020, General Election
          President
          Democrat        Republican
          Al Big          Bo Small          Misc.
Baker     1,200           800               3
Benton    2,000           700               0
Total     3,200           1,500             3
"""


def test_votes_by_county_in_ballot_order() -> None:
    found = parse_abstract([PRESIDENT], ballot(president=["Al Big", "Bo Small"]))
    assert found == {"president": {BAKER: [1200, 800, 3], BENTON: [2000, 700, 0]}}


def exits_4(text: str, contests: Ballot, message: str) -> None:
    with pytest.raises(StageError, match=message) as error:
        parse_abstract([text], contests)
    assert error.value.exit_code == 4


def test_a_column_that_does_not_add_up_is_an_error() -> None:
    exits_4(
        PRESIDENT.replace("1,200", "1,201"),
        ballot(president=["Al Big", "Bo Small"]),
        r"\[3201, 1500, 3\], not \[3200, 1500, 3\]",
    )


def test_candidates_in_another_order_are_an_error() -> None:
    exits_4(PRESIDENT, ballot(president=["Bo Small", "Al Big"]), "Al Big is not in the right place")


def test_a_missing_candidate_is_an_error() -> None:
    exits_4(PRESIDENT, ballot(president=["Al Big"]), "3 columns for 1 candidates")


def test_a_race_that_is_not_on_the_ballot_is_an_error() -> None:
    exits_4(PRESIDENT, ballot(governor=["Al Big"]), "president is not in ballots")


def test_a_table_goes_on_over_the_page() -> None:
    first, second = PRESIDENT.split("Benton")
    pages = [first, f"President\nAl Big   Bo Small   Misc.\nBenton{second}"]
    with_heading = [first, f"Al Big   Bo Small   Misc.\nBenton{second}"]
    contests = ballot(president=["Al Big", "Bo Small"])
    assert parse_abstract(with_heading, contests) == parse_abstract([PRESIDENT], contests)
    with pytest.raises(StageError):  # a new title starts a new table, and the first has no total
        parse_abstract(pages, contests)


def test_a_wide_race_is_joined_from_two_tables() -> None:
    left = "Governor\nAl Big   Bo Small\nBaker 10 20\nBenton 1 2\nTotal 11 22\n"
    right = "Governor\nCy Tall   Misc.\nBaker 5 0\nBenton 6 1\nTotal 11 1\n"
    found = parse_abstract([left + right], ballot(governor=["Al Big", "Bo Small", "Cy Tall"]))
    assert found["governor"] == {BAKER: [10, 20, 5, 0], BENTON: [1, 2, 6, 1]}


def test_the_end_of_a_long_row_can_wrap() -> None:
    text = "Governor\nAl Big   Bo Small   Misc.\nBaker 1,000 200\n  3,456\nTotal 1,000 200 3,456\n"
    found = parse_abstract([text], ballot(governor=["Al Big", "Bo Small"]))
    assert found["governor"] == {BAKER: [1000, 200, 3456]}


def test_a_recount_replaces_the_first_count() -> None:
    first = "Governor\nAl Big   Misc.\nBaker 10 0\nTotal 10 0\n"
    second = "Governor\nAutomatic Recount\nAl Big   Misc.\nBaker 11 0\nTotal 11 0\n"
    assert parse_abstract([first, second], ballot(governor=["Al Big"])) == {
        "governor": {BAKER: [11, 0]}
    }


def test_house_districts_are_told_apart_and_counties_without_votes_left_out() -> None:
    text = """
United States Representative, 1st District
Al Big   Misc.
Baker 10 0
Benton 0 0
Total 10 0
United States Representative, 2nd District
Bo Small   Misc.
Clackamas 7 1
Total 7 1
"""
    found = parse_abstract([text], ballot(us_house_1=["Al Big"], us_house_2=["Bo Small"]))
    assert found == {"us-house-1": {BAKER: [10, 0]}, "us-house-2": {CLACKAMAS: [7, 1]}}


@pytest.mark.parametrize(
    "other",
    [
        "State Senator, 3rd District\nCy Tall   Misc.\nBaker 5 5\nTotal 5 5\n",
        "Judge of the Supreme Court\nCy Tall   Misc.\nBaker 5 5\nTotal 5 5\n",
        "Measure 9: limits the powers of the Governor\nYes   No\nBaker 5 5\nTotal 5 5\n",
        "Voter registration by congressional district\nGovernor\nBaker 5 5\nTotal 5 5\n",
    ],
)
def test_other_tables_are_skipped(other: str) -> None:
    contests = ballot(president=["Al Big", "Bo Small"])
    assert parse_abstract([PRESIDENT, other], contests) == parse_abstract([PRESIDENT], contests)


def test_primaries_are_read_by_party() -> None:
    text = """
Governor
Democrat
Al Big   Misc.
Baker 10 0
Total 10 0
Republican
Bo Small   Misc.
Baker 7 1
Total 7 1
Independent
Cy Tall   Misc.
Baker 2 2
Total 2 2
"""
    found = parse_abstract([text], primary("DEM", ["Al Big"]) | primary("REP", ["Bo Small"]))
    assert found == {"governor DEM": {BAKER: [10, 0]}, "governor REP": {BAKER: [7, 1]}}


def test_suffixes_and_hyphens_in_surnames() -> None:
    text = "Governor\nBig, Jr.   DeRemer   Misc.\nBaker 1 2 0\nTotal 1 2 0\n"
    contests = ballot(governor=["Al Big, Jr.", "Lori Chavez-DeRemer"])
    assert parse_abstract([text], contests)["governor"] == {BAKER: [1, 2, 0]}


def transcription(tmp_path: Path, text: str) -> dict[str, Votes]:
    file = tmp_path / "t.txt"
    file.write_text(text, encoding="utf-8")
    return read_transcription(file, ballot(governor=["Al Big"]))


def test_transcriptions(tmp_path: Path) -> None:
    text = "# typed\n\n== governor (page 3)\nBaker 1,010 1\nTOTAL 1,010 1\n"
    assert transcription(tmp_path, text) == {"governor": {BAKER: [1010, 1]}}
    text = "== governor (page 3, no Misc.)\nBaker 1,010\nTOTAL 1,010\n"
    assert transcription(tmp_path, text) == {"governor": {BAKER: [1010]}}


@pytest.mark.parametrize(
    "text",
    [
        "== governor\nBaker 10 1\nTOTAL 11 1\n",
        "== governor\nBaker 10\nTOTAL 10\n",
        "== governor\nBaker 10 1\nBaker 10 1\nTOTAL 20 2\n",
        "== governor\nBaker 10 1\nAtlantis 4 4\nTOTAL 10 1\n",
        "== president\nBaker 10 1\nTOTAL 10 1\n",
    ],
)
def test_a_typing_mistake_exits_4(tmp_path: Path, text: str) -> None:
    with pytest.raises(StageError) as error:
        transcription(tmp_path, text)
    assert error.value.exit_code == 4
