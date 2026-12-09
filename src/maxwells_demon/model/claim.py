from pydantic import BaseModel, Field


class Claim(BaseModel):
    id: str
    statement: str
    status: str = "open"
    values: dict[str, float | list[float]] = Field(default_factory=dict)
    units: dict[str, str] = Field(default_factory=dict)
    source: dict = Field(default_factory=dict)
    checks: dict[str, str] = Field(default_factory=dict)
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: str | None = None
    aliases: list[str] = Field(default_factory=list)
