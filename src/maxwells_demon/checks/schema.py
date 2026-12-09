from maxwells_demon.checks import Finding, register
from maxwells_demon.checks.records import load_records, scan_ids


@register("schema")
def schema(project) -> list[Finding]:
    out = []
    for r in load_records(project):
        if r.error:
            out.append(Finding("error", "schema", r.rel, r.error))
        elif r.model.id != r.expected_id:
            out.append(Finding("error", "schema", r.rel,
                               f"id {r.model.id} does not match file name ID {r.expected_id}"))
    return out


@register("ids-unique")
def ids_unique(project) -> list[Finding]:
    out = []
    for id_, paths in scan_ids(project).items():
        if len(paths) > 1:
            for p in paths:
                others = ", ".join(x for x in paths if x != p)
                out.append(Finding("error", "ids-unique", p,
                                   f"duplicate id {id_} (also in {others})"))
    return out
