from maxwells_demon.aliases import alias_map
from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import scan_ids


@register("aliases", fast=True)
def aliases(project) -> list[Finding]:
    out: list[Finding] = []
    real = {i.casefold(): i for i in scan_ids(project)}
    for alias, ids in sorted(alias_map(project).items()):
        if len(ids) > 1:
            out.append(Finding("error", "aliases", f"claims/{ids[0]}.md",
                               f"alias '{alias}' is on {', '.join(sorted(ids))}"))
        other = real.get(alias)
        if other and any(i != other for i in ids):
            out.append(Finding("error", "aliases", f"claims/{ids[0]}.md",
                               f"alias '{alias}' is the ID of another record ({other})"))
    return out
