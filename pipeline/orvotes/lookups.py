import re
from dataclasses import dataclass
from functools import cache
from typing import Any, cast

import yaml

from orvotes.paths import PIPELINE_DIR


@dataclass(frozen=True)
class OfficeInfo:
    code: str
    name: str
    group: str
    index: bool = False


def load_yaml(name: str) -> Any:
    return yaml.safe_load((PIPELINE_DIR / name).read_text(encoding="utf-8"))


@cache
def offices() -> dict[str, OfficeInfo]:
    return {item["code"]: OfficeInfo(**item) for item in load_yaml("offices.yaml")}


def office_of(contest_id: str) -> tuple[OfficeInfo, int | None]:
    """A contest's office, and its district if it has one: us-house-2 is US House, 2."""
    if info := offices().get(contest_id):
        return info, None
    code, _, district = contest_id.rpartition("-")
    if code not in offices() or not district.isdigit():
        raise ValueError(f"{contest_id} is not a known contest")
    return offices()[code], int(district)


def _county_key(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


@cache
def all_counties() -> dict[str, str]:
    """County names by 5-digit FIPS code."""
    return cast("dict[str, str]", load_yaml("counties.yaml"))


@cache
def _counties_by_key() -> dict[str, str]:
    return {_county_key(name): fips for fips, name in all_counties().items()}


def county_fips(name: str) -> str | None:
    return _counties_by_key().get(_county_key(name))
