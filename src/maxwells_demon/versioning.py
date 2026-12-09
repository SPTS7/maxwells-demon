import re
from typing import Literal

import maxwells_demon


class VersionError(Exception):
    pass


def parse(v: str) -> tuple[int, ...]:
    s = v.strip()
    if s[:1] in ("v", "V"):
        s = s[1:]
    if not re.fullmatch(r"\d+(\.\d+)*", s):
        raise ValueError(f"not a dotted-integer version: {v!r}")
    return tuple(int(p) for p in s.split("."))


def compare(project) -> Literal["same", "newer", "older"]:
    local = parse(maxwells_demon.__version__)
    rec = parse(project.config.toolkit_version)
    n = max(len(local), len(rec))
    local += (0,) * (n - len(local))
    rec += (0,) * (n - len(rec))
    return "same" if local == rec else "newer" if local > rec else "older"


def older_message(project) -> str:
    return (f"this demon ({maxwells_demon.__version__}) is older than the project's "
            f"recorded version ({project.config.toolkit_version}); "
            "upgrade: uv tool upgrade maxwells-demon")


def newer_message(project) -> str:
    return (f"this demon ({maxwells_demon.__version__}) is newer than the project's "
            f"recorded version ({project.config.toolkit_version}); run demon sync")


def require_not_older(project) -> None:
    if compare(project) == "older":
        raise VersionError(older_message(project))
