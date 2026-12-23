"""`demon adopt`: bring an existing repository under demon on a branch, without losing anything."""

import functools
import sys
from pathlib import Path

import typer
from typer.core import TyperGroup

from maxwells_demon import gitutil
from maxwells_demon.adopt import AdoptError, apply as apply_mod, approval, report, split
from maxwells_demon.adopt import inventory as inv
from maxwells_demon.adopt import load_adopt_state, load_mapping
from maxwells_demon.adopt import start as start_mod
from maxwells_demon.adopt.mapping import (NEEDS_ANSWER, label_counts, label_hits, pending_lines,
                                          problems, resolve, show_batch)
from maxwells_demon.frontmatter import read_md
from maxwells_demon.gitutil import GitError
from maxwells_demon.project import Project
from maxwells_demon.resources import data_dir
from maxwells_demon.sync import SyncError
from maxwells_demon.versioning import VersionError

_ERRORS = (AdoptError, SyncError, VersionError, GitError)


class _AdoptGroup(TyperGroup):
    """`demon adopt <path>` is `demon adopt start <path>`."""

    def resolve_command(self, ctx, args):
        if args and args[0] not in self.commands and not args[0].startswith("-"):
            args = ["start", *args]
        return super().resolve_command(ctx, args)


def _fail(e: Exception):
    typer.echo(f"error: {e}", err=True)
    raise typer.Exit(1)


def _guarded(fn):
    """Import errors print `error: …` and exit 1."""
    @functools.wraps(fn)
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except _ERRORS as e:
            _fail(e)
    return wrapper


def _proj() -> Project:
    return Project.find(Path.cwd())


def register(app: typer.Typer) -> None:
    adopt = typer.Typer(cls=_AdoptGroup, no_args_is_help=True,
                        help="Import an existing repository onto a branch; nothing is deleted.")
    app.add_typer(adopt, name="adopt")

    @adopt.command("start")
    @_guarded
    def start(path: Path = typer.Argument(..., help="Root of the git repository to import.")
              ) -> None:
        """Begin an import on branch demon-adopt (the starting branch is never touched)."""
        proj = start_mod.start(path)
        st = load_adopt_state(proj)
        typer.echo(f"import started on branch {st.branch} (from {st.base[:7]})")
        typer.echo(inv.summary(inv.inventory(proj.root, st.base)))
        typer.echo("Next: open this folder in your agent and ask it to follow: demon adopt guide")

    @adopt.command("guide")
    @_guarded
    def guide() -> None:
        """Print the import procedure for the agent."""
        own = _proj().root / ".demon" / "skills" / "adopt-project" / "SKILL.md"
        if own.is_file():  # a project may override the guide
            typer.echo(read_md(own)[1].strip("\n"))
            return
        text = (data_dir() / "guides" / "adopt.md").read_text(encoding="utf-8")
        typer.echo(text.rstrip("\n"))

    @adopt.command("inventory")
    @_guarded
    def inventory(depth: int = typer.Option(2, "--depth", min=1, help="Folder depth.")) -> None:
        """Summarise the files tracked at the start commit."""
        proj = _proj()
        st = load_adopt_state(proj)
        typer.echo(inv.summary(inv.inventory(proj.root, st.base), depth=depth))

    @adopt.command("outline")
    @_guarded
    def outline(file: str = typer.Argument(..., help="A path tracked at the start commit."),
                level: int | None = typer.Option(None, "--level", min=1),
                grep: str | None = typer.Option(None, "--grep", help="Regex on heading text."),
                full: bool = typer.Option(False, "--full", help="Do not cut headings at 80 characters.")
                ) -> None:
        """Headings of a file as it was at the start commit, with line ranges."""
        proj = _proj()
        st = load_adopt_state(proj)
        rel = file.replace("\\", "/")
        if rel not in {i.path for i in inv.inventory(proj.root, st.base)}:
            raise AdoptError(f"{file} was not tracked at the start commit ({st.base[:7]}); "
                             "see demon adopt inventory")
        text = split.decode(gitutil.show_bytes(proj.root, st.base, rel) or b"", rel)
        out = split.render_outline(text, level, grep, full=full)
        if out:
            typer.echo(out)

    @adopt.command("status")
    @_guarded
    def status() -> None:
        """Batches, unmapped files, mapping problems and the stage."""
        proj = _proj()
        st = load_adopt_state(proj)
        mapping = load_mapping(proj)
        items = inv.inventory(proj.root, st.base)
        res = resolve(mapping, items)
        titles = {"B0": "plan", **{b.id: b.title for b in mapping.batches}}
        for batch, s in approval.status(proj).items():
            typer.echo(" ".join(x for x in (batch, titles.get(batch, "")) if x) + f": {s}")
        typer.echo(f"unmapped: {len(res.unmapped)}")
        for p in res.unmapped[:10]:
            typer.echo(f"  {p}")
        if len(res.unmapped) > 10:
            typer.echo(f"  … {len(res.unmapped) - 10} more")
        probs = problems(mapping, res, items)
        asks = [p for p in probs if NEEDS_ANSWER in p]
        if asks:
            typer.echo("needs your answer:")
            for p in asks:
                typer.echo(f"  {p}")
        for line in pending_lines(mapping):
            typer.echo(line)
        for w in label_counts(mapping, label_hits(mapping, inv.reader(proj.root, st.base))):
            typer.echo(f"warning: {w}")
        for p in probs:
            if NEEDS_ANSWER not in p:
                typer.echo(f"problem: {p}")
        typer.echo(f"stage: {st.stage}")

    @adopt.command("show")
    @_guarded
    def show(batch: str = typer.Argument(..., help="B0, B1, …")) -> None:
        """One batch of the mapping, as the user sees it before approving."""
        proj = _proj()
        st = load_adopt_state(proj)
        mapping = load_mapping(proj)
        items = inv.inventory(proj.root, st.base)
        typer.echo(show_batch(mapping, resolve(mapping, items), items, batch,
                              inv.reader(proj.root, st.base)), nl=False)

    @adopt.command("approve")
    @_guarded
    def approve(batch: str = typer.Argument(..., help="B0, B1, …")) -> None:
        """The user signs off one batch (interactive terminal only)."""
        approval.approve(_proj(), batch, stdin=sys.stdin, input_fn=input)
        typer.echo(f"approved {batch}")

    @adopt.command("apply")
    @_guarded
    def apply(dry_run: bool = typer.Option(False, "--dry-run",
                                           help="Show the plan; change nothing."),
              full: bool = typer.Option(False, "--full",
                                        help="With --dry-run, list every new record.")) -> None:
        """Move, archive and split as mapped, in one commit; then report coverage."""
        proj = _proj()
        if dry_run:
            p = apply_mod.plan(proj)
            typer.echo(p.summary(full=full), nl=False)
            if p.blocked:
                raise typer.Exit(1)
            return
        sha = apply_mod.apply(proj)
        typer.echo(f"applied ({sha[:7]})")
        r = report.build(proj)
        typer.echo(report.render(r), nl=False)
        if not r.ok:
            raise typer.Exit(1)

    @adopt.command("report")
    @_guarded
    def report_cmd() -> None:
        """Coverage report of the import; exit 1 unless it says OK."""
        r = report.build(_proj())
        typer.echo(report.render(r), nl=False)
        if not r.ok:
            raise typer.Exit(1)
