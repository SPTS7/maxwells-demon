from maxwells_demon import versioning
from maxwells_demon.checks import Finding, register

CONFIG = ".demon/config.yaml"


@register("toolkit-version", fast=True)
def toolkit_version(project) -> list[Finding]:
    try:
        state = versioning.compare(project)
    except ValueError:
        v = project.config.toolkit_version
        return [Finding("warning", "toolkit-version", CONFIG,
                        f"unreadable toolkit_version '{v}' in {CONFIG}")]
    if state == "newer":
        return [Finding("warning", "toolkit-version", CONFIG, versioning.newer_message(project))]
    if state == "older":
        return [Finding("warning", "toolkit-version", CONFIG, versioning.older_message(project))]
    if versioning.layout_ahead(project):
        return [Finding("warning", "toolkit-version", CONFIG,
                        versioning.layout_ahead_message(project))]
    if (n := versioning.pending_count(project)):
        return [Finding("warning", "toolkit-version", CONFIG, versioning.pending_message(n))]
    return []
