import importlib
import pkgutil

import typer

from maxwells_demon import __version__, commands

app = typer.Typer(help="Maxwell's demon: enforce the scientific method.", no_args_is_help=True)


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
