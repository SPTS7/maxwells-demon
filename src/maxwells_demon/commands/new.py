from pathlib import Path

import typer

from maxwells_demon import new as creators
from maxwells_demon.gitutil import GitError
from maxwells_demon.literature import summaries
from maxwells_demon.literature.store import RefsError
from maxwells_demon.project import Project


def register(app: typer.Typer) -> None:
    sub = typer.Typer(help="Create a study, claim, decision, review, summary or paper.",
                     no_args_is_help=True)
    app.add_typer(sub, name="new")

    def _out(project: Project, make) -> None:
        try:
            path = make()
        except (creators.NewError, GitError, summaries.SummaryError, RefsError) as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(1)
        typer.echo(f"created {path.relative_to(project.root).as_posix()}")

    @sub.command("study")
    def study(slug: str, question: str = typer.Option(..., "--question")) -> None:
        proj = Project.find(Path.cwd())
        _out(proj, lambda: creators.new_study(proj, slug, question))

    @sub.command("claim")
    def claim(statement: str,
              run: str = typer.Option(None, "--run", help="Run the values come from; makes "
                                                          "the claim `measured`."),
              value: list[str] = typer.Option([], "--value", metavar="NAME=FILE#KEY+-ERR_KEY[:UNIT]",
                                              help="A value read from the run's JSON output "
                                                   "(typed, name=1.2+-0.1, only without --run); repeat.")) -> None:
        proj = Project.find(Path.cwd())
        _out(proj, lambda: creators.new_claim(proj, statement, run, value))

    @sub.command("decision")
    def decision(slug: str) -> None:
        proj = Project.find(Path.cwd())
        _out(proj, lambda: creators.new_decision(proj, slug))

    @sub.command("review")
    def review(target: str, level: str = typer.Option("", "--level", help="L1 or L2 "
                                                       "(default: L2 for a paper, else L1)."),
               by: str = typer.Option(None, "--by", help="person or model; detected if "
                                                         "not given."),
               reviewer: str = typer.Option(None, "--reviewer",
                                            help="Name, or the model ID.")) -> None:
        proj = Project.find(Path.cwd())
        policy = proj.config.review
        lvl = level or (policy.promotion_level if target.startswith(("C-", "S-"))
                        else policy.external_level)
        _out(proj, lambda: creators.new_review(proj, target, lvl, by, reviewer))

    @sub.command("summary")
    def summary(key: str, type: str = typer.Option(..., "--type"),
                abstract_only: bool = typer.Option(False, "--abstract-only")) -> None:
        proj = Project.find(Path.cwd())
        _out(proj, lambda: summaries.new_summary(proj, key, type, abstract_only))

    @sub.command("paper")
    def paper(slug: str, title: str = typer.Option("", "--title"),
              study: list[str] = typer.Option([], "--study", help="Study ID; repeat.")
              ) -> None:
        proj = Project.find(Path.cwd())
        _out(proj, lambda: creators.new_paper(
            proj, slug, title, study,
            warn=lambda m: typer.echo(f"warning: {m}", err=True)))
