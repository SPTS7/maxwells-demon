import re
from typing import Literal

import maxwells_demon
from maxwells_demon import migrations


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
            f"recorded version ({project.config.toolkit_version}); run demon migrate")


def layout_ahead(project) -> bool:
    return project.config.layout > migrations.latest()


def pending_count(project) -> int:
    return max(0, migrations.latest() - project.config.layout)


def pending_message(n: int) -> str:
    return f"{n} layout migration(s) pending; run demon migrate"


def layout_ahead_message(project) -> str:
    return (f"this project's layout ({project.config.layout}) is newer than "
            f"this demon knows ({migrations.latest()}); "
            "upgrade: uv tool upgrade maxwells-demon")


def require_not_older(project) -> None:
    if compare(project) == "older":
        raise VersionError(older_message(project))
    if layout_ahead(project):
        raise VersionError(layout_ahead_message(project))
