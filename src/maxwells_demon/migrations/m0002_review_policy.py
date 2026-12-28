"""0002: what 0.6 adds to a project: a recorded review policy, and `explore/`.

A project that has no `review.policy` keeps the rules it was made with (`each`); the key
is written so that the choice is visible and can be changed."""
from __future__ import annotations

from io import StringIO

from ruamel.yaml import YAML

from maxwells_demon.migrations import Op, Write, migration

CONFIG = ".demon/config.yaml"
EXPLORE = "explore/**"
ATTRIBUTE = "explore/** -text"


def _config(project) -> list[Op]:
    path = project.root / CONFIG
    yaml = YAML()  # round-trip: comments and key order are kept
    yaml.preserve_quotes = True
    data = yaml.load(path.read_text(encoding="utf-8"))
    changed = False
    review = data.get("review")
    if review is None:
        data["review"] = review = {}
    if "policy" not in review:
        review["policy"] = "each"
        changed = True
    exclude = data.get("cache_exclude")
    if exclude is not None and EXPLORE not in exclude:  # absent: the default has it
        exclude.append(EXPLORE)
        changed = True
    if not changed:
        return []
    out = StringIO()
    yaml.dump(data, out)
    return [Write(CONFIG, out.getvalue())]


def _attributes(project) -> list[Op]:
    path = project.root / ".gitattributes"
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n") if path.is_file() else ""
    if ATTRIBUTE in text.split("\n"):
        return []
    if text and not text.endswith("\n"):
        text += "\n"
    return [Write(".gitattributes", text + ATTRIBUTE + "\n")]


@migration(2, "review policy and explore/")
def plan(project) -> list[Op]:
    return _config(project) + _attributes(project)
