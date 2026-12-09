"""Harness adapters: pure functions from content to a `{path: text}` map.
Add one with `@adapter("name")` in a module of this package."""
import importlib
import pkgutil
from dataclasses import dataclass, field
from typing import Callable

from maxwells_demon.model.agent import AgentDef
from maxwells_demon.model.mcp import McpConfig
from maxwells_demon.model.skill import SkillDef
from maxwells_demon.project import Project


@dataclass
class Rendered:
    files: dict[str, str] = field(default_factory=dict)  # posix path -> text
    skills_dir: str | None = None
    notes: list[str] = field(default_factory=list)


Adapter = Callable[[Project, dict[str, AgentDef], dict[str, SkillDef], McpConfig], Rendered]
ADAPTERS: dict[str, Adapter] = {}


def adapter(name: str):
    def deco(fn: Adapter) -> Adapter:
        ADAPTERS[name] = fn
        return fn
    return deco


def load_adapters() -> dict[str, Adapter]:
    for m in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{m.name}")
    return ADAPTERS
