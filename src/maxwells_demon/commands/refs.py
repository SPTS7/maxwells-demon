from pathlib import Path

import typer

from maxwells_demon.gitutil import GitError
from maxwells_demon.literature import refresh as lit
from maxwells_demon.literature.citations import used_by
from maxwells_demon.literature.fetch import FetchError, fetch_open_access
from maxwells_demon.literature.render import links, short_cite
from maxwells_demon.literature.store import RefsError, add_ref, load_refs, pdf_dir, want
from maxwells_demon.literature.summaries import load_summaries
from maxwells_demon.project import Project

ERRORS = (RefsError, FetchError, lit.RefsCommitError, GitError, OSError)


def _fail(e: Exception) -> None:
    typer.echo(f"error: {e}", err=True)
    raise typer.Exit(1)


def _fail_line(e: Exception) -> None:
    """An unexpected record error, as one clean line."""
    typer.echo(f"error: {' '.join(str(e).split()) or type(e).__name__}", err=True)
    raise typer.Exit(1)


def _print_report(r: lit.RefsReport) -> None:
    for old, key, how in r.renamed:
        typer.echo(f"renamed: {old} -> {key}.pdf ({how})")
    for name, reason in r.unmatched:
        typer.echo(f"unmatched: {name} — {reason}")
    for key, old, new in r.status_changes:
        typer.echo(f"{key}: {old} -> {new}")
    if r.to_summarize:
        typer.echo(f"to summarise from full text: {', '.join(r.to_summarize)}")
    if n := r.counts.get("wanted", 0):
        typer.echo(f"wanted: {n} ({r.wanted_high} high) — literature/WANTED.md")
    typer.echo(f"wrote {', '.join(r.written)}" if r.written else "up to date")


def _refresh(proj: Project, commit: bool) -> None:
    try:
        report = lit.refresh(proj)
    except ERRORS as e:
        _fail(e)
    _print_report(report)
    if not commit:
        return
    try:
        sha = lit.commit(proj, report)
    except ERRORS as e:
        _fail(e)
    typer.echo(f"committed {sha[:7]}" if sha else "nothing committed")


def register(app: typer.Typer) -> None:
    sub = typer.Typer(help="Keep the literature record: file PDFs dropped into "
                           "literature/refs/, settle statuses, regenerate WANTED.md, "
                           "references.bib and summaries/INDEX.md.",
                      invoke_without_command=True)
    app.add_typer(sub, name="refs")

    @sub.callback()
    def main(ctx: typer.Context,
             commit: bool = typer.Option(False, "--commit",
                                         help="Commit refs.yaml and the generated files.")
             ) -> None:
        """Without a subcommand: file dropped PDFs and regenerate the literature record."""
        if ctx.invoked_subcommand is not None:
            if commit:
                typer.echo("error: --commit applies to bare `demon refs`; run the "
                           "subcommand, then `demon refs --commit`", err=True)
                raise typer.Exit(1)
            return
        _refresh(Project.find(Path.cwd()), commit)

    @sub.command("add")
    def add(title: str = typer.Option(..., "--title"),
            author: list[str] = typer.Option(..., "--author", help='"Family, Given"; repeat'),
            year: int = typer.Option(..., "--year"),
            why: str = typer.Option(..., "--why"),
            doi: str | None = typer.Option(None, "--doi"),
            arxiv: str | None = typer.Option(None, "--arxiv"),
            url: str | None = typer.Option(None, "--url"),
            venue: str | None = typer.Option(None, "--venue"),
            kind: str | None = typer.Option(None, "--kind"),
            wanted_by: list[str] = typer.Option([], "--wanted-by"),
            priority: str = typer.Option("medium", "--priority"),
            key: str | None = typer.Option(None, "--key")) -> None:
        """Add a reference to literature/refs.yaml (status wanted)."""
        proj = Project.find(Path.cwd())
        try:
            k = add_ref(proj, title=title, authors=author, year=year, why=why, doi=doi,
                        arxiv=arxiv, url=url, venue=venue, kind=kind, wanted_by=wanted_by,
                        priority=priority, key=key)
        except ERRORS as e:
            _fail(e)
        typer.echo(f"added {k}; run demon refs")

    @sub.command("want")
    def want_cmd(key: str,
                 by: list[str] = typer.Option([], "--by", help="S-nnn, C-nnnn, Q-nn or "
                                                               "papers/<slug>; repeat"),
                 priority: str | None = typer.Option(None, "--priority")) -> None:
        """Record who wants a known reference, or raise its priority."""
        proj = Project.find(Path.cwd())
        try:
            ref = want(proj, key, by, priority)
        except ERRORS as e:
            _fail(e)
        who = ", ".join(ref.wanted_by) or "nobody"
        typer.echo(f"{key}: {ref.status}, priority {ref.priority}, wanted by {who}; "
                   "run demon refs")

    @sub.command("show")
    def show(key: str) -> None:
        """Show one reference: status, links, PDF, summary and who uses it."""
        proj = Project.find(Path.cwd())
        try:
            refs = load_refs(proj)
            if key not in refs:
                raise RefsError(f"unknown reference key {key}")
            r = refs[key]
            pdf = pdf_dir(proj) / f"{key}.pdf"
            rel_pdf = pdf.relative_to(proj.root).as_posix()
            rec = load_summaries(proj).get(key)
            users = used_by(proj, refs, key)
        except ERRORS as e:
            _fail(e)
        except Exception as e:  # a malformed record elsewhere: one line, no traceback
            _fail_line(e)
        typer.echo(f"{short_cite(r)}: {r.title}")
        typer.echo(f"status: {r.status} · priority: {r.priority}")
        typer.echo(f"why: {r.why}" if r.why else "why: (not given)")
        typer.echo("links: " + (" · ".join(f"{n} {u}" for n, u in links(r)) or "none"))
        typer.echo(f"pdf: {rel_pdf}" if pdf.is_file() and pdf.stat().st_size > 0
                   else f"pdf: not present ({rel_pdf})")
        if rec is None:
            typer.echo("no summary")
        elif rec.model is None:
            typer.echo(f"summary: {rec.rel} (unreadable: run demon check)")
        else:
            typer.echo(f"summary: {rec.rel} (read: {rec.model.read})")
        typer.echo(f"used by: {', '.join(users) or 'none'}")

    @sub.command("fetch")
    def fetch(keys: list[str] = typer.Argument(None, metavar="[KEY]...")) -> None:
        """Download open-access arXiv PDFs (only with auto_fetch_open_access: true)."""
        proj = Project.find(Path.cwd())
        try:
            outcomes = fetch_open_access(proj, load_refs(proj), keys or None)
        except ERRORS as e:
            _fail(e)
        except Exception as e:  # a malformed record: one line, no traceback
            _fail_line(e)
        for key, outcome in outcomes:
            typer.echo(f"{key}: {outcome}")
        _refresh(proj, commit=False)
