"""Compare our county votes with OpenElections, which typed the same returns independently.

Usage: uv run python scripts/check_openelections.py FOLDER_OF_CSV_FILES

The files are from https://github.com/openelections/openelections-data-or. They have gaps and
mistakes of their own, so a difference is something to look up, not proof that ours is wrong.
"""

import re
import sys
from pathlib import Path

import pandas as pd

from orvotes.lookups import county_fips
from orvotes.paths import Paths

OFFICES = (
    (r"^president", "president"),
    (r"^u\.?s\.? senat", "us-senate"),
    (r"^u\.?s\.? (house|rep)", "us-house"),
    (r"^governor", "governor"),
    (r"^secretary of state", "secretary-of-state"),
    (r"^(state )?treasurer", "treasurer"),
    (r"^attorney general", "attorney-general"),
)
KEYS = ["election_id", "contest_id", "county_id", "surname"]


def surname(name: str) -> str:
    name = re.split(r"\s*(?:/|&| and )\s*", name)[0].replace("’", "'")
    if re.search(r"write|misc", name, re.IGNORECASE):
        return "write-in"
    first, comma, _ = name.partition(",")
    words = re.sub(r"[.*()]", "", first if comma else name).lower().split()
    while len(words) > 1 and words[-1] in ("jr", "sr", "ii", "iii"):
        words.pop()
    return words[-1] if words else ""


def contest(office: str, district: str) -> str | None:
    for pattern, code in OFFICES:
        if re.match(pattern, office.strip(), re.IGNORECASE):
            number = re.search(r"\d+", f"{district} {office.partition('.')[2]}")
            if code == "us-house":
                return f"{code}-{int(number[0])}" if number else None
            return code
    return None


def read(file: Path) -> pd.DataFrame:
    match = re.search(r"(\d{8})__or__(primary|general)", file.name)
    assert match, file.name
    day, kind = f"{match[1][:4]}-{match[1][4:6]}-{match[1][6:]}", match[2]
    raw = pd.read_csv(file, dtype=str, keep_default_na=False, on_bad_lines="skip")
    raw.columns = raw.columns.str.strip().str.lower()
    if "precinct" in raw:
        raw = raw[~raw["precinct"].str.contains("total", case=False)]
    district = raw["district"] if "district" in raw else pd.Series("", index=raw.index)
    votes = pd.to_numeric(raw["votes"].str.replace(",", ""), errors="coerce")
    party = raw["party"].str.strip().str[:1].str.upper().map({"D": "-dem", "R": "-rep"})
    rows = pd.DataFrame(
        {
            "election_id": f"{day}_{kind}" + (party if kind == "primary" else ""),
            "contest_id": [contest(o, d) for o, d in zip(raw["office"], district, strict=True)],
            "county_id": raw["county"].map(county_fips),
            "surname": raw["candidate"].map(surname),
            "votes": votes,
        }
    ).dropna()
    return rows.groupby(KEYS, as_index=False)["votes"].sum()


def main(folder: Path) -> None:
    ours = pd.read_parquet(Paths.default().build / "results.parquet")
    ours = ours[ours["geography"] == "county"]
    ours = ours.assign(surname=ours["candidate"].map(surname))
    ours = ours.groupby([*KEYS, "candidate"], as_index=False)["votes"].sum()
    checked: list[pd.DataFrame] = []
    for file in sorted(folder.glob("*__or__*.csv")):
        both = ours.merge(read(file), on=KEYS, suffixes=("", "_theirs"))
        both = both[both["surname"] != "write-in"]
        same = both["votes"] == both["votes_theirs"]
        print(f"{file.name}: {same.sum():,} of {len(both):,} county results match")
        checked.append(both.assign(file=file.name, same=same))
    every = pd.concat(checked)
    cells = every.groupby([*KEYS, "candidate", "votes"])["same"].any()
    print(f"\n{cells.sum():,} of {len(cells):,} match in at least one file; ours has {len(ours):,}")
    left = every[~every.set_index([*KEYS, "candidate", "votes"]).index.isin(cells[cells].index)]
    left = left.assign(gap=left["votes_theirs"] - left["votes"])
    by_race = left.groupby(["file", "election_id", "contest_id", "candidate"])
    summary = by_race["gap"].agg(["count", "sum"]).reset_index()
    print(summary.to_string(index=False))
    left.to_csv(folder / "differences.csv", index=False)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
