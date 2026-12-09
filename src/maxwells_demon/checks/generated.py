"""Generated files must match what the generator would write now."""
from maxwells_demon.checks import Finding, register
from maxwells_demon.index import index_path, render_claims_index


@register("generated-current")
def generated_current(project) -> list[Finding]:
    """A claims index that exists must be current. A missing index is not flagged
    (it is opt-in until the first `demon index`)."""
    path = index_path(project)
    if not path.is_file():
        return []
    try:
        current = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        current = None
    if current != render_claims_index(project):
        return [Finding("error", "generated-current", "claims/INDEX.md", "run demon index")]
    return []
