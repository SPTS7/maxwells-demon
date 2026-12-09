"""Harness files must be what `demon sync` would write now."""
from maxwells_demon import sync, versioning
from maxwells_demon.checks import Finding, register


@register("sync-current", fast=True)
def sync_current(project) -> list[Finding]:
    if not (project.root / sync.GENERATED).is_file():
        return [Finding("warning", "sync-current", sync.GENERATED,
                        "harness files were never generated; run demon sync")]
    try:
        if versioning.compare(project) != "same":
            return []  # the toolkit-version warning covers it
        if versioning.pending_count(project) or versioning.layout_ahead(project):
            return []  # likewise: demon migrate comes first
    except ValueError:
        return []
    try:
        stale = sync.stale(project)
    except sync.SyncError as e:
        return [Finding("error", "sync-current", e.path or sync.GENERATED, str(e))]
    except versioning.VersionError as e:
        return [Finding("error", "sync-current", sync.CONFIG, str(e))]
    return [Finding("error", "sync-current", p, "run demon sync") for p in stale]
