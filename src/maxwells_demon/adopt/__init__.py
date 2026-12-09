"""Bring an existing research repository under demon without losing anything."""

from pathlib import Path, PurePath

from pydantic import BaseModel, ValidationError
from ruamel.yaml.error import YAMLError

from maxwells_demon.frontmatter import read_yaml, write_yaml
from maxwells_demon.model.adopt import AdoptState, Mapping

ADOPT_DIR = ".demon/adopt"
BRANCH = "demon-adopt"
PLAN_BATCH = "B0"
MAPPING_FILE = f"{ADOPT_DIR}/mapping.yaml"
STATE_FILE = f"{ADOPT_DIR}/state.yaml"


class AdoptError(Exception):
    """An import step refused; the message says why and what to do."""


def _root(project) -> Path:
    """A Project or a path to the repository root."""
    return Path(project) if isinstance(project, (str, PurePath)) else Path(project.root)


def _loc(loc: tuple) -> str:
    out = ""
    for part in loc:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out


def _problems(e: ValidationError) -> list[str]:
    lines = []
    for err in e.errors():
        msg = err["msg"].removeprefix("Value error, ")
        if err["type"] == "extra_forbidden":
            msg = "unknown key"
        where = _loc(err["loc"])
        lines.append(f"{where}: {msg}" if where else msg)
    return lines


def _load(project, rel: str, model: type[BaseModel]):
    path = _root(project) / rel
    try:
        data = read_yaml(path)
    except YAMLError as e:
        raise AdoptError(f"{rel}: not valid YAML: {' '.join(str(e).split())}") from None
    if not isinstance(data, dict):
        raise AdoptError(f"{rel}: must be a mapping of keys, got {type(data).__name__}")
    try:
        return model(**data)
    except ValidationError as e:
        body = "\n".join(f"  {p}" for p in _problems(e))
        raise AdoptError(f"{rel}: {e.error_count()} problem(s)\n{body}") from None


def load_adopt_state(project) -> AdoptState:
    if not (_root(project) / STATE_FILE).is_file():
        raise AdoptError("no import in progress; start one: demon adopt <path>")
    return _load(project, STATE_FILE, AdoptState)


def save_adopt_state(project, state: AdoptState) -> None:
    path = _root(project) / STATE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    write_yaml(path, state.model_dump())


def load_mapping(project) -> Mapping:
    if not (_root(project) / MAPPING_FILE).is_file():
        raise AdoptError(f"{MAPPING_FILE}: missing; no import in progress? "
                         "start one: demon adopt <path>")
    return _load(project, MAPPING_FILE, Mapping)
