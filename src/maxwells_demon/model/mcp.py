"""MCP servers declared in `.demon/mcp.yaml` (env var names only, never values)."""
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, model_validator

from maxwells_demon.frontmatter import read_yaml, write_yaml

EnvName = Annotated[str, StringConstraints(pattern=r"^[A-Z_][A-Z0-9_]*$")]


class McpServer(BaseModel):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    command: list[str] | None = None
    url: str | None = None
    env: list[EnvName] = Field(default_factory=list)
    # capability -> tool names ([] = every tool of the server)
    capabilities: dict[str, list[str]]

    @model_validator(mode="after")
    def _check(self) -> "McpServer":
        if (self.command is None) == (self.url is None):
            raise ValueError("give exactly one of command or url")
        if self.command is not None and not self.command:
            raise ValueError("command must not be empty")
        if not self.capabilities:
            raise ValueError("declare at least one capability")
        return self


class McpConfig(BaseModel):
    servers: list[McpServer] = Field(default_factory=list)

    def providers(self, capability: str) -> list[tuple[McpServer, list[str]]]:
        return [(s, list(s.capabilities[capability]))
                for s in self.servers if capability in s.capabilities]


def _path(project):
    return project.root / ".demon" / "mcp.yaml"


def load_mcp(project) -> McpConfig:
    p = _path(project)
    if not p.is_file():
        return McpConfig()
    data = read_yaml(p)
    return McpConfig.model_validate(dict(data) if data else {})


def save_mcp(project, cfg: McpConfig) -> None:
    p = _path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    write_yaml(p, cfg.model_dump(exclude_none=True))
