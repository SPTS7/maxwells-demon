"""`papers/<slug>/paper.yaml`: a paper's metadata. The paper's ID is its folder name."""
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

RUN_REF = r"^S-\d{3,}/R-[\w-]+$"
SLUG = r"^[a-z0-9][a-z0-9-]*$"
FIGURE_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_RUN_REF = re.compile(RUN_REF)
_STUDY = re.compile(r"^S-\d{3,}$")
_CLAIM = re.compile(r"^C-\d{4,}$")


def _figures_path(p: str) -> str:
    """A posix path relative to the paper folder, inside `figures/`, that cannot escape."""
    if "\\" in p:
        raise ValueError(f"{p!r}: use '/' (no backslash)")
    if any(ord(c) < 32 for c in p):
        raise ValueError(f"{p!r}: no control characters")
    if p.startswith("/") or re.match(r"^[A-Za-z]:", p):
        raise ValueError(f"{p!r}: must be relative to the paper folder")
    parts = p.split("/")
    if any(s in ("", ".", "..") for s in parts):
        raise ValueError(f"{p!r}: no empty, '.' or '..' segments")
    if parts[0] != "figures" or len(parts) < 2:
        raise ValueError(f"{p!r}: must be a file under figures/")
    return p


def _each(pattern: re.Pattern, what: str, values: list[str]) -> list[str]:
    for v in values:
        if not pattern.fullmatch(v):
            raise ValueError(f"{v!r} is not a {what} (pattern {pattern.pattern})")
    return values


class Figure(BaseModel):
    output: str
    script: str | None = None
    runs: list[str] = Field(default_factory=list)
    schematic: bool = False

    @field_validator("output")
    @classmethod
    def _output(cls, v: str) -> str:
        return _figures_path(v)

    @field_validator("script")
    @classmethod
    def _script(cls, v: str | None) -> str | None:
        return None if v is None else _figures_path(v)

    @field_validator("runs")
    @classmethod
    def _runs(cls, v: list[str]) -> list[str]:
        return _each(_RUN_REF, "run reference <study id>/<run id>", v)

    @model_validator(mode="after")
    def _kind(self) -> "Figure":
        if self.schematic and (self.script is not None or self.runs):
            raise ValueError("a schematic figure takes no script and no runs")
        if not self.schematic and self.script is None:
            raise ValueError("a figure needs a script (or schematic: true)")
        for p in (self.output, self.script or ""):
            if p.endswith((".prov.json", ".inputs.json")):
                raise ValueError(f"{p!r}: .prov.json and .inputs.json names are reserved "
                                 "for demon")
        if self.output == self.script:
            raise ValueError("output and script must be different files")
        return self


class LegacyTags(BaseModel):
    """A manuscript's own claim-id tag form, kept while the paper moves to `[C-NNNN]`."""
    pattern: str  # a regex with one group capturing the old id, e.g. `\\[L ([\\d.]+)\\]`

    @field_validator("pattern")
    @classmethod
    def _pattern(cls, v: str) -> str:
        try:
            rx = re.compile(v)
        except re.error as e:
            raise ValueError(f"legacy_tags pattern is not a regex: {e}") from e
        if rx.groups != 1:
            raise ValueError("legacy_tags pattern needs exactly one group, the old id")
        if rx.match(""):
            raise ValueError("legacy_tags pattern must not match the empty string")
        return v


class PaperMeta(BaseModel):
    slug: str = Field(pattern=SLUG)
    title: str = ""
    venue: str | None = None
    status: Literal["draft", "submitted", "published", "dropped"] = "draft"
    studies: list[str] = Field(default_factory=list)
    claims: list[str] = Field(default_factory=list)
    figures: dict[str, Figure] = Field(default_factory=dict)
    untagged_ok: list[float | str] = Field(default_factory=list)
    legacy_tags: LegacyTags | None = None
    figure_command: list[str] = Field(default_factory=lambda: ["uv", "run", "python"],
                                      min_length=1)
    figure_timeout: int = Field(default=600, gt=0)  # seconds per figure script

    @field_validator("studies")
    @classmethod
    def _studies(cls, v: list[str]) -> list[str]:
        return _each(_STUDY, "study ID", v)

    @field_validator("claims")
    @classmethod
    def _claims(cls, v: list[str]) -> list[str]:
        return _each(_CLAIM, "claim ID", v)

    @field_validator("figures")
    @classmethod
    def _figure_names(cls, v: dict[str, Figure]) -> dict[str, Figure]:
        _each(FIGURE_NAME, "figure name", list(v))
        scripts = {f.script for f in v.values() if f.script}
        seen: dict[str, str] = {}
        for name, f in v.items():
            if f.output in scripts:
                raise ValueError(f"figure {name}: output {f.output} is a figure script")
            if f.output in seen:
                raise ValueError(f"figures {seen[f.output]} and {name} have the same "
                                 f"output {f.output}")
            seen[f.output] = name
        return v
