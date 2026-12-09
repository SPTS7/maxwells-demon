"""Generated files must match what the generator would write now."""
from maxwells_demon.checks import Finding, register
from maxwells_demon.index import (archive_files, archive_index_path, index_path,
                                  render_archive_index, render_claims_index)
from maxwells_demon.registry import registry_path, render_registry, routines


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


@register("generated-current-archive")
def archive_current(project) -> list[Finding]:
    """A stale archive index is an error; a missing one (with archived files) a warning."""
    path = archive_index_path(project)
    rel = "archive/INDEX.md"
    if not path.is_file():
        if archive_files(project):
            return [Finding("warning", "generated-current", rel, "run demon index")]
        return []
    try:
        current = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        current = None
    if current != render_archive_index(project):
        return [Finding("error", "generated-current", rel, "run demon index")]
    return []


@register("generated-current-registry")
def registry_current(project) -> list[Finding]:
    """A stale library registry is an error; a missing one (with routines present) a warning."""
    path = registry_path(project)
    rel = "library/REGISTRY.md"
    if not path.is_file():
        if routines(project):
            return [Finding("warning", "generated-current", rel, "run demon index")]
        return []
    try:
        current = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        current = None
    if current != render_registry(project):
        return [Finding("error", "generated-current", rel, "run demon index")]
    return []
