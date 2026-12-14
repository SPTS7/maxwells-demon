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


FULL = False  # `demon check --full`: rules print every finding, not a capped summary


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


def run_checks(project: Project, fast: bool = False, full: bool = False) -> list[Finding]:
    global FULL
    FULL = full
    try:
        return _run(project, fast)
    finally:
        FULL = False


def _run(project: Project, fast: bool) -> list[Finding]:
    _load_rules()
    findings: list[Finding] = []
    for name, is_fast, fn in RULES:
        if fast and not is_fast:
            continue
        try:
            findings.extend(fn(project))
        except Exception as e:  # one broken rule must not hide the others
            findings.append(Finding("error", "rule-crash", "", f"{name}: {e}"))
    return findings
