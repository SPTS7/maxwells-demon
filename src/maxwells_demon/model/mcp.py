"""MCP servers declared in `.demon/mcp.yaml` (env var names only, never values).

`demon mcp add` rewrites the file from the parsed model: comments and keys the model does
not know are not kept."""
import io
import os
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, ValidationError, model_validator

from maxwells_demon.frontmatter import _yaml, read_yaml

EnvName = Annotated[str, StringConstraints(pattern=r"^[A-Z_][A-Z0-9_]*$")]
MCP_YAML = ".demon/mcp.yaml"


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

    @model_validator(mode="after")
    def _unique(self) -> "McpConfig":
        seen: set[str] = set()
        for s in self.servers:
            if s.name in seen:
                raise ValueError(f"server name {s.name!r} is declared more than once "
                                 f"in {MCP_YAML}")
            seen.add(s.name)
        return self

    def providers(self, capability: str) -> list[tuple[McpServer, list[str]]]:
        return [(s, list(s.capabilities[capability]))
                for s in self.servers if capability in s.capabilities]


def _path(project):
    return project.root / ".demon" / "mcp.yaml"


def load_mcp(project) -> McpConfig:
    """Raises ValueError (pydantic's ValidationError is one) naming the problem."""
    p = _path(project)
    if not p.is_file():
        return McpConfig()
    data = read_yaml(p)
    try:
        return McpConfig.model_validate(dict(data) if data else {})
    except ValidationError as e:
        raise ValueError(f"{MCP_YAML}: {' '.join(str(e).split())}") from e


def dump_mcp(cfg: McpConfig) -> str:
    buf = io.StringIO()
    _yaml().dump(cfg.model_dump(exclude_none=True), buf)
    return buf.getvalue()


def save_mcp(project, cfg: McpConfig, text: str | None = None) -> None:
    p = _path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".demon-tmp")  # never leave a truncated file
    try:
        tmp.write_bytes((dump_mcp(cfg) if text is None else text).encode("utf-8"))
        os.replace(tmp, p)
    finally:
        tmp.unlink(missing_ok=True)
