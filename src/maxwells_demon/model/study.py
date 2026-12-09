from typing import Literal

from pydantic import BaseModel, Field


class Amendment(BaseModel):
    id: str
    hash: str
    results_seen: bool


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
