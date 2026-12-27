"""The state's abstract of votes: one table per race, with a row per county and a total.

Every abstract is laid out by hand, so the reader takes nothing on trust. A race is used only
when its column count matches the ballot, the ballot's surnames stand in the heading in the
same order, and every column adds up to the printed total.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from pypdf import PdfReader

from orvotes.errors import StageError
from orvotes.lookups import all_counties, county_fips
from orvotes.normalize.ballots import Ballot, Contest

Votes = dict[str, list[int]]  # by county code, in ballot order with "Misc." last

_COUNTY_NAMES = "|".join(name.replace(" ", r"\s*") for name in all_counties().values())
_ROW = re.compile(rf"^\W*({_COUNTY_NAMES}|TOTALS?)\b[\s.:_\-,]*(\d[\d,.*\s]*)$", re.IGNORECASE)
_NUMBER = re.compile(r"\d[\d,.]*")
_ONLY_NUMBERS = re.compile(r"[\d,\s]{4,}")
_DISTRICT = re.compile(r"\b(\d+) ?(?:st|nd|rd|th)", re.IGNORECASE)
_PARTY = re.compile(r"\b(democrat|republican|independent|nonpartisan)", re.IGNORECASE)
_PARTIES = {"d": "DEM", "r": "REP", "i": "IND", "n": "NON"}
_YES_NO = re.compile(r"\byes\b.*\bno\b", re.IGNORECASE)
_REGISTRATION = re.compile(r"voter registration by", re.IGNORECASE)
_RECOUNT = re.compile(r"recount", re.IGNORECASE)
_NOISE = re.compile(
    r"oregon secretary of state|official results|abstracts? of votes|write.in\b|^\W*nominee\b"
    r"|^\W*elected\b|indicates|nomination exists|^\W*\d+\W*$|(primary|general) election$",
    re.IGNORECASE,
)
# In order: "State Senator" and "Vice President" must not pass for the federal offices.
_OFFICES: tuple[tuple[re.Pattern[str], str | None], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), office)
    for pattern, office in (
        (r"vice president|state (senat|house|repr)|judge|justice|court|attorney,? .*county", None),
        (r"district attorney|measure|superintendent|commissioner|labor", None),
        (r"\bpresident\b", "president"),
        (r"\bsenator\b", "us-senate"),
        (r"representative|congress", "us-house"),
        (r"\bgovernor\b", "governor"),
        (r"secretary of state", "secretary-of-state"),
        (r"treasurer", "treasurer"),
        (r"attorney general", "attorney-general"),
    )
)
_SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}


@dataclass
class Table:
    page: int
    heading: list[str]
    rows: dict[str, list[int]] = field(default_factory=dict)
    total: list[int] | None = None
    misc: bool = True  # whether the last column counts write-ins


def read_abstract(pdf: Path, ballot: Ballot, transcribed: Path) -> dict[str, Votes]:
    """Votes by race. A race in the transcription is taken from there, not from the PDF."""
    found = read_transcription(transcribed, ballot) if transcribed.exists() else {}
    rest = {key: contest for key, contest in ballot.items() if key not in found}
    if rest and pdf.exists():
        pages = (page.extract_text(extraction_mode="layout") for page in PdfReader(pdf).pages)
        found |= parse_abstract(pages, rest, known=set(ballot))
    if missing := sorted(ballot.keys() - found.keys()):
        raise StageError(4, f"{pdf.name}: no votes for {', '.join(missing)}")
    return found


def read_transcription(path: Path, ballot: Ballot) -> dict[str, Votes]:
    """Tables typed from a scan: "== race (note)", then a county and its votes on each line.

    A note that says "no Misc." marks a table without that column.
    """
    tables: dict[str, Table] = {}
    key = ""
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.startswith("#"):
            continue
        if line.startswith("=="):
            key, _, note = line.strip("= ").partition(" (")
            if key in tables or key not in ballot:
                raise StageError(4, f"{path.name}: {key} is listed twice or not on the ballot")
            tables[key] = Table(number, [], misc="no misc" not in note.lower())
        elif match := _ROW.match(line):
            _add_row(tables[key], match, f"{path.name} line {number}")
        else:
            raise StageError(4, f"{path.name}: cannot read line {number}: {line}")
    return {
        key: _checked([table], ballot[key], f"{path.name}: {key}") for key, table in tables.items()
    }


def parse_abstract(
    pages: Iterable[str], ballot: Ballot, known: set[str] | None = None
) -> dict[str, Votes]:
    known = known or set(ballot)
    primary = any(contest.election.primary_party for contest in ballot.values())
    races: dict[str, list[Table]] = {}
    office = district = party = None
    names: list[str] = []
    for table in read_tables(pages):
        names, recount = [], False
        for line in table.heading:
            recount = recount or _RECOUNT.search(line) is not None
            title = _office(line)
            if title is not None:
                office, district, party = title or None, None, None
            if number := _DISTRICT.search(line):
                district = int(number[1])
            if label := _PARTY.search(line):
                party = _PARTIES[label[1][0].lower()]
            if title is not None or number or label:
                names = []
            else:
                names.append(line)
        if any(_YES_NO.search(line) for line in table.heading):
            office = None  # a measure, whose text can name any office
        if office is None or party in ("IND", "NON") or (office == "us-house" and not district):
            continue
        key = f"{office}-{district}" if office == "us-house" else office
        key += f" {party}" if primary else ""
        if key not in known:
            raise StageError(4, f"page {table.page}: {key} is not in ballots.yaml")
        if key in ballot:
            table.heading = names
            races[key] = [table] if recount else [*races.get(key, []), table]
    return {key: _checked(tables, ballot[key], key) for key, tables in races.items()}


def read_tables(pages: Iterable[str]) -> list[Table]:
    """Every run of county rows, with the lines printed above it."""
    tables: list[Table] = []
    heading: list[str] = []
    last: list[int] = []
    for page, text in enumerate(pages, start=1):
        if _REGISTRATION.search(text):
            continue
        for line in text.split("\n"):
            short = re.sub(r"\s{3,}", "   ", line.strip())
            if match := _ROW.match(short):
                current = tables[-1] if tables else None
                if current is None or not _continues(current, heading, match[1]):
                    current = Table(page, heading)
                    tables.append(current)
                heading = []
                last = _add_row(current, match, f"page {page}")
            elif last and not heading and _ONLY_NUMBERS.fullmatch(short):
                last += _numbers(short)  # the end of a long row, on a line of its own
            elif short and not _NOISE.search(short):
                heading.append(line.rstrip())
    return tables


def _continues(table: Table, heading: list[str], name: str) -> bool:
    """True for the next row of a table, which can start a new page under a repeated heading."""
    if table.total is not None:
        return False
    if name.lower().startswith("total"):
        return True
    titled = any(
        _office(line) is not None or _DISTRICT.search(line) or _PARTY.search(line)
        for line in heading
    )
    county = _county(name)
    return not titled and county not in table.rows and county > max(table.rows, default="")


def _add_row(table: Table, match: re.Match[str], where: str) -> list[int]:
    votes = _numbers(match[2])
    if match[1].lower().startswith("total"):
        table.total = votes
        return votes
    county = _county(match[1])
    if county in table.rows:
        raise StageError(4, f"{where}: {match[1]} is listed twice")
    table.rows[county] = votes
    return votes


def _county(name: str) -> str:
    fips = county_fips(name)
    if fips is None:
        raise StageError(4, f"{name} is not a county")
    return fips


def _numbers(text: str) -> list[int]:
    return [int(re.sub(r"\D", "", number)) for number in _NUMBER.findall(text)]


def _office(line: str) -> str | None:
    """The office a title line names, "" for one we leave out, or None for other lines."""
    if re.match(r"\W*county\b", line, re.IGNORECASE):
        return None
    for pattern, office in _OFFICES:
        if pattern.search(line):
            return office or ""
    return None


def _checked(tables: list[Table], contest: Contest, where: str) -> Votes:
    """Join a race's tables side by side, and prove them against the ballot and the totals."""
    votes: Votes = {county: [] for county in tables[0].rows}
    left = list(contest.candidates)
    for table in tables:
        widths = {len(row) for row in table.rows.values()}
        if table.total is None and len(table.rows) == 1:
            table.total = next(iter(table.rows.values()))  # a district inside one county
        if table.total is None or widths != {len(table.total)}:
            raise StageError(4, f"{where}: rows have {sorted(widths)} columns, total {table.total}")
        if table.rows.keys() != votes.keys():
            raise StageError(4, f"{where}: its tables list different counties")
        sums = [sum(column) for column in zip(*table.rows.values(), strict=True)]
        if sums != table.total:
            raise StageError(4, f"{where}: columns add up to {sums}, not {table.total}")
        names, left = left[: len(sums)], left[len(sums) :]
        if table.heading:
            _check_names([c.name for c in names], table.heading, where)
        for county, row in table.rows.items():
            votes[county] += row
    columns = len(next(iter(votes.values())))
    if columns != len(contest.candidates) + tables[-1].misc:
        raise StageError(4, f"{where}: {columns} columns for {len(contest.candidates)} candidates")
    return {county: row for county, row in votes.items() if any(row)}


def _check_names(names: list[str], heading: list[str], where: str) -> None:
    column = -1
    for name in names:
        surname = _surname(name)
        places = [
            match.start()
            for part in dict.fromkeys((surname, surname.rpartition("-")[2]))
            for line in heading
            for match in re.finditer(rf"(?<![a-z]){re.escape(part)}", line, re.IGNORECASE)
        ]
        after = [place for place in places if place > column]
        if not after:
            printed = " / ".join(" ".join(line.split()) for line in heading)
            raise StageError(4, f"{where}: {name} is not in the right place in “{printed}”")
        column = min(after)


def _surname(name: str) -> str:
    words = name.replace(",", "").replace(".", "").split()
    while words[-1].lower() in _SUFFIXES:
        words.pop()
    return words[-1]
