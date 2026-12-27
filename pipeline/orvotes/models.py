from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PartyCode = Literal[
    "DEM", "REP", "LIB", "GRN", "IND", "PRG", "CON", "REF", "WFP", "SOC", "WRI", "OTH"
]
ElectionType = Literal["general", "special", "primary"]
Geography = Literal["county", "precinct"]


class ResultRow(BaseModel):
    """One candidate's votes in one county or precinct."""

    model_config = ConfigDict(extra="forbid")

    election_id: str
    election_date: str
    election_type: ElectionType
    primary_party: Literal["DEM", "REP"] | None
    contest_id: str
    office: str
    district: int | None
    geography: Geography
    county_id: str = Field(pattern=r"^41\d{3}$")
    unit_id: str
    vintage: str | None
    candidate: str
    party: PartyCode
    votes: int = Field(ge=0)
    source_id: str


RESULT_COLUMNS: list[str] = list(ResultRow.model_fields)
