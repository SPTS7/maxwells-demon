"""figures: every manuscript figure is declared, and every made figure is current.

Fast: provenance is compared using the run hashes recorded in each run's
metadata.json; only the script and the figure file are hashed. A missing store object
is caught by `demon figure` / `demon export`, not here."""
import json

from maxwells_demon import figures as fg
from maxwells_demon import papers
from maxwells_demon.checks import Finding, register

IMAGES = {".pdf", ".png", ".svg", ".eps", ".jpg", ".jpeg"}


@register("figures")
def figures_rule(project) -> list[Finding]:
    out: list[Finding] = []
    by_ref: fg.RunIndex | None = None
    for rec in papers.load_papers(project):
        if rec.error or rec.model.status == "dropped":
            continue  # paper-schema reports unreadable papers
        m = rec.model

        def err(path, msg):
            out.append(Finding("error", "figures", path, msg))

        def warn(path, msg):
            out.append(Finding("warning", "figures", path, msg))

        for f in papers.manuscript_files(rec):
            for ref, line in papers.figure_refs(f):
                if fg.match_ref(ref, rec) is None:
                    err(f.rel, f"line {line}: figure {ref} is not declared in paper.yaml")

        if by_ref is None and any(not f.schematic for f in m.figures.values()):
            by_ref = fg.runs_by_ref(project)  # once per rule call
        for name in sorted(m.figures):
            fig = m.figures[name]
            if fig.schematic:
                continue
            ok = True
            script = rec.dir / fig.script
            script_rel = f"{rec.dir.relative_to(project.root).as_posix()}/{fig.script}"
            if not script.is_file():
                err(rec.rel, f"figure {name}: script {fig.script} does not exist")
                ok = False
            else:
                text = script.read_bytes().decode("utf-8", errors="replace")
                for sid in sorted(set(fg.STUDY_ID.findall(text))):
                    if sid not in m.studies:
                        err(script_rel, f"{fig.script} names {sid}, which this paper "
                                        "does not list")
            try:
                fg.resolve_runs(project, rec, name, by_ref)
            except fg.FigureError as e:
                err(rec.rel, f"figure {name}: {e}")
                ok = False
            if not fig.runs:
                warn(rec.rel, f"figure {name} has no runs: declare its runs or mark it "
                              "schematic")
            if ok and not _current(project, rec, name, fig, by_ref):
                err(rec.rel, f"figure {name} is missing or stale; run: "
                             f"demon figure {rec.slug} {name}")

        declared = {(rec.dir / f.output).resolve() for f in m.figures.values()}
        fdir = rec.dir / "figures"
        if fdir.is_dir():
            for p in sorted(fdir.rglob("*")):
                if (p.is_file() and p.suffix.lower() in IMAGES
                        and p.resolve() not in declared):
                    rel = p.relative_to(project.root).as_posix()
                    warn(rel, f"{p.relative_to(rec.dir).as_posix()} is not the output of "
                              "any figure in paper.yaml")
    return out


def _current(project, rec, name, fig, by_ref) -> bool:
    side = fg.prov_path(rec, name)
    if not (rec.dir / fig.output).is_file() or not side.is_file():
        return False
    try:
        have = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return have == fg.expected_prov(project, rec, name, by_ref)
