import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Amendment(BaseModel):
    id: str
    hash: str
    results_seen: bool


def _old_path(v: str) -> str:
    """A path in the old repository: relative to its root, posix form."""
    if not v.strip():
        raise ValueError("path must not be empty")
    if "\\" in v:
        raise ValueError(f"path {v!r}: use / as the separator, not \\")
    if v.startswith("/") or re.match(r"[A-Za-z]:", v):
        raise ValueError(f"path {v!r}: must be relative to the repository root")
    return v


class ImportedAmendment(BaseModel):
    """Where one imported amendment's text came from (its own old file)."""
    model_config = ConfigDict(extra="forbid")
    commit: str  # original commit of the amendment text
    path: str  # old path of the file holding the amendment text

    @field_validator("path")
    @classmethod
    def _check_path(cls, v: str) -> str:
        return _old_path(v)


class Imported(BaseModel):
    """Where an adopted study's preregistration came from in the old repository."""
    model_config = ConfigDict(extra="forbid")
    path: str  # old path of the preregistration text
    commit: str  # original commit of the preregistration text
    amendments: dict[str, ImportedAmendment] = Field(default_factory=dict)  # A-nn -> source

    @field_validator("path")
    @classmethod
    def _check_path(cls, v: str) -> str:
        return _old_path(v)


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
