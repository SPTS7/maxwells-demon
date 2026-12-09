from typing import Literal

from pydantic import BaseModel, Field

ClaimStatus = Literal["exact", "measured", "literature", "open", "refuted"]
CheckState = Literal["verified", "unverified", "blocked", "inferred"]


class Claim(BaseModel):
    id: str
    statement: str
    status: ClaimStatus = "open"
    values: dict[str, float | list[float]] = Field(default_factory=dict)
    units: dict[str, str] = Field(default_factory=dict)
    source: dict = Field(default_factory=dict)
    checks: dict[str, CheckState] = Field(default_factory=dict)
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: str | None = None
    aliases: list[str] = Field(default_factory=list)
