"""Values read from a run's JSON outputs by address: `result.json#fit.alpha`.

A claim stores the address of each value (`source.values`), so a number is tied to the
place that produced it. Finding the same digits somewhere in the outputs is not enough:
most misattributed numbers do occur in some file (arXiv 2610.38691).
"""
import json
from pathlib import Path

from maxwells_demon import cache


class OutputError(ValueError):
    """The address does not lead to a number."""


def read_value(project, run_dir: Path, meta, address: str) -> float:
    """The number at `<file>#<key>.<key>…` (list items by index) of a recorded run."""
    name, sep, keys = address.partition("#")
    if not sep or not keys:
        raise OutputError(f"{address}: write <file>.json#<key>.<key>")
    if name not in meta.outputs:
        raise OutputError(f"{meta.run_id} has no output {name} "
                          f"(it has: {', '.join(sorted(meta.outputs)) or 'none'})")
    path = (cache.object_path(project, meta.outputs[name]) if name in meta.stored_only
            else run_dir / "outputs" / name)
    try:
        node = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise OutputError(f"{name} of {meta.run_id} cannot be read as JSON") from e
    for key in keys.split("."):
        try:
            node = node[int(key)] if isinstance(node, list) else node[key]
        except (KeyError, IndexError, ValueError, TypeError):
            raise OutputError(f"{name} of {meta.run_id} has no {keys}") from None
    if isinstance(node, bool) or not isinstance(node, (int, float)):
        raise OutputError(f"{address} of {meta.run_id} is not a number")
    return float(node)
