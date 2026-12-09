from typing import Literal

from pydantic import BaseModel, Field


class Amendment(BaseModel):
    id: str
    hash: str
    results_seen: bool


class Imported(BaseModel):
    """Where an adopted study's preregistration came from in the old repository."""
    path: str  # old path of the preregistration text
    commit: str  # original commit of the preregistration text
    amendments: dict[str, str] = Field(default_factory=dict)  # A-nn -> original commit


class StudyMeta(BaseModel):
    id: str
    slug: str
    question: str = Field(pattern=r"^Q-\d{2}$")
    status: Literal["draft", "preregistered", "running", "analysed",
                    "reviewed", "closed", "on-hold", "dropped"]
    mode: Literal["confirmatory", "exploratory"] = "confirmatory"
    lock_hash: str | None = None
    amendments: list[Amendment] = Field(default_factory=list)
    verdict: Literal["supported", "refuted", "inconclusive", "exploratory"] | None = None
    imported: Imported | None = None
