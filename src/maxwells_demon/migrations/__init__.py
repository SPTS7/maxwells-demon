"""Numbered layout migrations. `.demon/config.yaml` records `layout`, the number of the
last migration applied; a migration with a higher number is pending.

Each module `mNNNN_<name>.py` in this package registers one migration with
`@migration(NNNN, title)`. Its `plan(project)` reads the working tree and returns the
operations still needed there (an already-migrated tree gives `[]`); it never writes.
`maxwells_demon.migrate` validates and executes them.

Release rule: every new migration bumps `maxwells_demon.__version__`. A project's layout
must never be above what the demon pinned for it (CI, `toolkit_version`) knows.

This package must not import `maxwells_demon.sync` or `maxwells_demon.migrate`: sync
asks it whether migrations are pending, and migrate imports sync.
"""
from __future__ import annotations

import importlib
import pkgutil
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from maxwells_demon.project import Project


@dataclass(frozen=True)
class Move:
    src: str
    dst: str


@dataclass(frozen=True)
class Write:
    path: str
    text: str


@dataclass(frozen=True)
class Delete:
    path: str


Op = Move | Write | Delete


@dataclass
class Migration:
    number: int
    title: str
    plan: Callable[["Project"], list[Op]]


_registry: dict[int, Migration] = {}
_MODULE = re.compile(r"m\d{4}_\w+")


def migration(number: int, title: str):
    """Register the decorated `plan(project) -> list[Op]` as migration `number`."""
    def deco(fn: Callable[["Project"], list[Op]]):
        old = _registry.get(number)
        if old is not None and (old.plan.__module__, old.plan.__qualname__) != (
                fn.__module__, fn.__qualname__):
            raise RuntimeError(f"migration {number:04d} registered twice")
        _registry[number] = Migration(number, title, fn)
        return fn
    return deco


def _import_all() -> None:
    for info in pkgutil.iter_modules(__path__):
        if _MODULE.fullmatch(info.name):
            importlib.import_module(f"{__name__}.{info.name}")


def all_migrations() -> list[Migration]:
    """Every shipped migration, sorted; RuntimeError unless numbered exactly 1..n."""
    _import_all()
    ms = sorted(_registry.values(), key=lambda m: m.number)
    if [m.number for m in ms] != list(range(1, len(ms) + 1)):
        raise RuntimeError("migrations must be numbered 1..n without gaps: "
                           + ", ".join(f"{m.number:04d}" for m in ms))
    return ms


def latest() -> int:
    """The number of the newest migration (0 when there is none)."""
    ms = all_migrations()
    return ms[-1].number if ms else 0
