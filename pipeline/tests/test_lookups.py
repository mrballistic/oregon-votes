import pytest

from orvotes.elections import general_election_day
from orvotes.lookups import all_counties, county_fips, office_of


@pytest.mark.parametrize(
    ("contest", "office", "district"),
    [
        ("president", "President", None),
        ("us-house-2", "US Representative", 2),
        ("labor-commissioner", "Labor Commissioner", None),
    ],
)
def test_offices(contest: str, office: str, district: int | None) -> None:
    info, number = office_of(contest)
    assert (info.name, number) == (office, district)


@pytest.mark.parametrize("contest", ["mayor", "mayor-3", "us-house-x"])
def test_unknown_contests_are_an_error(contest: str) -> None:
    with pytest.raises(ValueError, match=contest):
        office_of(contest)


def test_counties() -> None:
    assert len(all_counties()) == 36
    assert county_fips("HOOD RIVER") == county_fips("Hoodriver") == "41027"
    assert county_fips("Atlantis") is None


@pytest.mark.parametrize(
    ("year", "day"), [(1992, "1992-11-03"), (2016, "2016-11-08"), (2022, "2022-11-08")]
)
def test_general_election_day(year: int, day: str) -> None:
    assert general_election_day(year) == day
