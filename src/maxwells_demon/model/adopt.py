"""Schemas of an import: the mapping the agent writes and the state of the import.

Every model forbids unknown keys, so a misspelt key is an error, not a silent default."""

import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from maxwells_demon.model.claim import ClaimStatus
from maxwells_demon.model.paper import SLUG


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


PartKind = Literal["claim", "prereg", "amendment", "decision", "log", "note"]

# Per kind: (required fields, optional fields). Fields not listed are forbidden.
_PART_FIELDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "claim": (("alias", "statement"), ("label", "values", "units")),
    "prereg": (("study",), ("lock_commit",)),
    "amendment": (("study", "results_seen"), ("lock_commit",)),
    "decision": (("slug",), ("date", "outcome")),
    "log": (("month",), ()),
    "note": (("to",), ()),
}
_COMMON = {"kind", "lines"}


class Part(_Strict):
    """A line range of a split file that becomes one record."""
    kind: PartKind
    lines: tuple[int, int]  # 1-based, inclusive, in the file as of the start commit
    alias: str | None = None
    statement: str | None = None
    label: str | None = None
    values: dict = Field(default_factory=dict)
    units: dict = Field(default_factory=dict)
    study: str | None = None
    results_seen: bool | None = None
    lock_commit: str | None = None
    slug: str | None = None
    date: datetime.date | None = None
    outcome: str | None = None
    month: str | None = None
    to: str | None = None

    @model_validator(mode="after")
    def _by_kind(self) -> "Part":
        a, b = self.lines
        if not 1 <= a <= b:
            raise ValueError(f"lines must be [a, b] with 1 <= a <= b, got [{a}, {b}]")
        required, optional = _PART_FIELDS[self.kind]
        for f in sorted(self.model_fields_set - _COMMON - set(required) - set(optional)):
            raise ValueError(f"{self.kind} does not take {f!r}")
        for f in required:
            if getattr(self, f) is None:
                raise ValueError(f"{self.kind} needs {f}")
        if self.kind == "log" and not re.fullmatch(r"\d{4}-\d{2}", self.month):
            raise ValueError(f"log month must be YYYY-MM, got {self.month!r}")
        if self.kind == "decision" and not re.match(SLUG, self.slug):
            raise ValueError(f"decision slug {self.slug!r} must match {SLUG}")
        return self


_RULE_GROUPS: dict[str, tuple[set[str], set[str]]] = {
    "claim": ({"alias", "statement"}, {"label"}),
    "decision": ({"title"}, {"date"}),
    "log": ({"date"}, set()),
}


def _compile(field: str, pattern: str) -> re.Pattern:
    try:
        return re.compile(pattern)
    except re.error as e:
        raise ValueError(f"{field} is not a valid regex: {e}") from None


class SectionRule(_Strict):
    """Every heading matching `heading` starts one record of `kind`."""
    kind: Literal["claim", "decision", "log"]
    heading: str
    within: str | None = None  # regex on an ancestor heading
    alias_prefix: str = ""

    @model_validator(mode="after")
    def _groups(self) -> "SectionRule":
        rx = _compile("heading", self.heading)
        if self.within is not None:
            _compile("within", self.within)
        required, _ = _RULE_GROUPS[self.kind]
        missing = sorted(required - set(rx.groupindex))
        if missing:
            groups = ", ".join(f"(?P<{g}>...)" for g in missing)
            raise ValueError(f"{self.kind} heading must define {groups}")
        return self


Action = Literal["move", "archive", "keep", "split"]


class Entry(_Strict):
    """What happens to the files `from` names."""
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    from_: str = Field(alias="from")  # a path, or a glob in gitutil.glob_match's dialect
    action: Action
    reason: str
    to: str | None = None
    parts: list[Part] = Field(default_factory=list)
    sections: list[SectionRule] = Field(default_factory=list)
    results_seen: bool | None = None
    lock_commit: str | None = None

    @field_validator("reason")
    @classmethod
    def _reason(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("reason must not be blank")
        return v

    @model_validator(mode="after")
    def _by_action(self) -> "Entry":
        allowed = {"move": {"to", "results_seen", "lock_commit"},
                   "split": {"parts", "sections"}}.get(self.action, set())
        for f in ("to", "parts", "sections", "results_seen", "lock_commit"):
            if f in self.model_fields_set and f not in allowed:
                raise ValueError(f"{self.action} does not take {f}")
        if self.action == "move" and not self.to:
            raise ValueError("move needs to")
        if self.action == "split" and not (self.parts or self.sections):
            raise ValueError("split needs parts or sections")
        return self


class QuestionDecl(_Strict):
    id: str = Field(pattern=r"^Q-\d{2}$")
    question: str
    status: str = "open"


class StudyDecl(_Strict):
    id: str = Field(pattern=r"^S-\d{3}$")
    slug: str = Field(pattern=SLUG)
    question: str = Field(pattern=r"^Q-\d{2}$")
    status: Literal["on-hold", "dropped", "preregistered"] = "on-hold"
    mode: Literal["confirmatory", "exploratory"] = "confirmatory"
    why: str


class Batch(_Strict):
    id: str = Field(pattern=r"^B[1-9]\d*$")
    title: str
    entries: list[Entry]


def _unique(kind: str, ids: list[str]) -> None:
    seen: set[str] = set()
    for i in ids:
        if i in seen:
            raise ValueError(f"duplicate {kind} id {i}")
        seen.add(i)


class Mapping(_Strict):
    """.demon/adopt/mapping.yaml: where every tracked file of the old repository goes."""
    version: Literal[1]
    name: str
    status_map: dict[str, ClaimStatus] = Field(default_factory=dict)
    questions: list[QuestionDecl] = Field(default_factory=list)
    studies: list[StudyDecl] = Field(default_factory=list)
    batches: list[Batch] = Field(default_factory=list)

    @field_validator("status_map")
    @classmethod
    def _no_literature(cls, v: dict[str, str]) -> dict[str, str]:
        for label, status in v.items():
            if status == "literature":
                raise ValueError(f"{label}: literature claims need a source; map to open; "
                                 "record sources with demon refs add")
        return v

    @model_validator(mode="after")
    def _consistent(self) -> "Mapping":
        _unique("question", [q.id for q in self.questions])
        _unique("study", [s.id for s in self.studies])
        _unique("batch", [b.id for b in self.batches])
        declared = {q.id for q in self.questions}
        for s in self.studies:
            if s.question not in declared:
                raise ValueError(f"study {s.id} names undeclared question {s.question}")
        return self


class AdoptState(_Strict):
    """.demon/adopt/state.yaml. `approved` is a cache; history is the authority."""
    base: str  # the commit the import started from
    branch: str
    from_branch: str | None = None  # the branch the import started from
    stage: Literal["mapping", "applied"] = "mapping"
    approved: dict[str, str] = Field(default_factory=dict)  # batch id -> batch hash
