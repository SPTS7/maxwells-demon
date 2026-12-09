"""Generated files must match what the generator would write now."""
from maxwells_demon.checks import Finding, register
from maxwells_demon.index import index_path, render_claims_index


@register("generated-current")
def generated_current(project) -> list[Finding]:
    """A stale claims index is an error; a missing one (with claims present) a warning."""
    path = index_path(project)
    if not path.is_file():
        if project.claims_dir.is_dir() and any(project.claims_dir.glob("C-*.md")):
            return [Finding("warning", "generated-current", "claims/INDEX.md", "run demon index")]
        return []
    try:
        current = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        current = None
    if current != render_claims_index(project):
        return [Finding("error", "generated-current", "claims/INDEX.md", "run demon index")]
    return []
