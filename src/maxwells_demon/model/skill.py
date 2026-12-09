"""A skill: a folder with `SKILL.md` (front matter + body) and any supporting files."""
from pydantic import BaseModel, Field, field_validator

from maxwells_demon.model.agent import one_line


class SkillDef(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    description: str
    # MCP capability -> fallback text when no server provides it (None: no fallback).
    needs: dict[str, str | None] = Field(default_factory=dict)
    body: str
    # posix path inside the skill folder -> text; SKILL.md included verbatim.
    files: dict[str, str] = Field(default_factory=dict)

    @field_validator("description")
    @classmethod
    def _desc(cls, v: str) -> str:
        v = one_line(v)
        if not v.startswith("Use when"):
            raise ValueError("must start with 'Use when'")
        return v
