"""Rule registry for `demon check`. Add a rule with @register("name", fast=True)."""
import importlib
import pkgutil
from dataclasses import dataclass
from typing import Callable, Literal

from maxwells_demon.project import Project


@dataclass
class Finding:
    level: Literal["error", "warning"]
    rule: str
    path: str
    message: str


Rule = tuple[str, bool, Callable[[Project], list[Finding]]]
RULES: list[Rule] = []


def register(name: str, fast: bool = True):
    def deco(fn: Callable[[Project], list[Finding]]):
        RULES.append((name, fast, fn))
        return fn
    return deco


def _load_rules() -> None:
    for m in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{m.name}")


def run_checks(project: Project, fast: bool = False) -> list[Finding]:
    _load_rules()
    findings: list[Finding] = []
    for _name, is_fast, fn in RULES:
        if fast and not is_fast:
            continue
        findings.extend(fn(project))
    return findings
