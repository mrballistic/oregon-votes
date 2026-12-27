"""Who was on each ballot, from ballots.yaml."""

from dataclasses import dataclass
from pathlib import Path
from typing import cast, get_args

import yaml

from orvotes.elections import Election
from orvotes.errors import StageError
from orvotes.lookups import office_of
from orvotes.models import ElectionType, PartyCode
from orvotes.paths import PIPELINE_DIR


@dataclass(frozen=True)
class Candidate:
    name: str
    party: PartyCode


@dataclass(frozen=True)
class Contest:
    election: Election
    id: str
    candidates: tuple[Candidate, ...]

    @property
    def key(self) -> str:
        """How the abstract's tables and the transcriptions name this race."""
        party = self.election.primary_party
        return f"{self.id} {party}" if party else self.id


# Contests of one abstract by key, for example "governor" or "us-house-2 DEM".
Ballot = dict[str, Contest]


def load_ballots(raw: Path) -> dict[str, Ballot]:
    """Ballots by abstract, for example "2020-05-19_primary". A dataset can bring its own."""
    own = raw / "ballots.yaml"
    path = own if own.exists() else PIPELINE_DIR / "ballots.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {abstract: _ballot(abstract, contests) for abstract, contests in data.items()}


def _ballot(abstract: str, contests: dict[str, list[str]]) -> Ballot:
    day, _, kind = abstract.partition("_")
    ballot: Ballot = {}
    for key, listed in contests.items():
        contest_id, _, party = key.partition(" ")
        if (kind == "primary") != (party in ("DEM", "REP")):
            raise StageError(4, f"ballots.yaml: {abstract} {key}: a primary names its party")
        office_of(contest_id)
        election = Election(day, cast("ElectionType", kind), party or None)  # type: ignore[arg-type]
        candidates = tuple(_candidate(text, party, f"{abstract} {key}") for text in listed)
        ballot[key] = Contest(election, contest_id, candidates)
    return ballot


def _candidate(text: str, primary: str, where: str) -> Candidate:
    name, _, party = (part.strip() for part in text.partition("|"))
    code = party or primary
    if code not in get_args(PartyCode) or (party and primary):
        raise StageError(4, f"ballots.yaml: {where}: {text} has no usable party")
    return Candidate(name, cast("PartyCode", code))
