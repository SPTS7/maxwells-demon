from pathlib import Path

from ruamel.yaml import YAML

_FENCE = "---"


def _yaml() -> YAML:
    y = YAML()
    y.preserve_quotes = True
    y.default_flow_style = False
    return y


def _plain(obj):
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_plain(v) for v in obj]
    return obj


def read_yaml(path: Path) -> dict:
    with Path(path).open("r", encoding="utf-8") as f:
        data = _yaml().load(f)
    return data if data is not None else {}


def write_yaml(path: Path, data: dict) -> None:
    with Path(path).open("w", encoding="utf-8", newline="\n") as f:
        _yaml().dump(data, f)


def read_md(path: Path) -> tuple[dict, str]:
    text = Path(path).read_text(encoding="utf-8").replace("\r\n", "\n")
    if not text.startswith(_FENCE + "\n"):
        return {}, text
    end = text.find("\n" + _FENCE + "\n", len(_FENCE))
    if end == -1:
        return {}, text
    meta = _yaml().load(text[len(_FENCE) + 1:end]) or {}
    return meta, text[end + len(_FENCE) + 2:]


def write_md(path: Path, meta: dict, body: str) -> None:
    import io
    buf = io.StringIO()
    _yaml().dump(meta, buf)
    with Path(path).open("w", encoding="utf-8", newline="\n") as f:
        f.write(f"{_FENCE}\n{buf.getvalue()}{_FENCE}\n{body}")
