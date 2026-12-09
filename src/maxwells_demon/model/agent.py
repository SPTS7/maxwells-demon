"""An agent role: front matter of a `<name>.md` file plus its body."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ROLES = ("setup", "researcher", "reviewer", "writer", "librarian", "clerk")
TIERS = {"strong": "opus", "standard": "sonnet", "fast": "haiku"}
# Capabilities every harness provides; any other capability is served by an MCP server.
BUILTIN_CAPABILITIES = ("read", "edit", "shell", "web")
# Appended by adapters to every role; never written in a role file.
RETURN_CONTRACT = ("Write your full output to the file named above. Reply in at most "
                   "10 lines: Done: what you did. File: the path. Verdict: if any. "
                   "Numbers: the key ones as value ± u with units and run ID or [C-nnnn]. "
                   "Blockers: what stops you. "
                   "Ask: any question only the user can answer; never guess it.")


def one_line(v: str, limit: int | None = None) -> str:
    v = v.strip()
    if not v or "\n" in v:
        raise ValueError("must be one non-empty line")
    if limit is not None and len(v) > limit:
        raise ValueError(f"must be at most {limit} characters")
    return v


class AgentDef(BaseModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    description: str
    tier: Literal["strong", "standard", "fast"]
    capabilities: list[str] = Field(default_factory=list)
    may_edit: list[str] = Field(default_factory=list)
    inputs: str
    output: str
    body: str

    @field_validator("description")
    @classmethod
    def _desc(cls, v: str) -> str:
        return one_line(v, 200)
