import importlib
import pkgutil
import sys

import typer
from typer.core import TyperGroup

from maxwells_demon import __version__, commands
from maxwells_demon.gitutil import GitError
from maxwells_demon.project import ConfigError, NotAProject


class _DemonGroup(TyperGroup):
    def invoke(self, ctx):
        try:
            return super().invoke(ctx)
        except NotAProject as e:
            typer.echo(f"error: not a maxwells-demon project ({e})", err=True)
            sys.exit(2)
        except ConfigError as e:
            typer.echo(f"error: {e}", err=True)
            sys.exit(2)
        except GitError as e:  # last resort: a git failure is an error, not a traceback
            typer.echo(f"error: {e}", err=True)
            sys.exit(1)


app = typer.Typer(cls=_DemonGroup, help="Maxwell's demon: enforce the scientific method.", no_args_is_help=True)


def _version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def main(version: bool = typer.Option(
        False, "--version", callback=_version, is_eager=True,
        help="Show version and exit.")) -> None:
    pass


for _m in pkgutil.iter_modules(commands.__path__):
    importlib.import_module(f"{commands.__name__}.{_m.name}").register(app)
