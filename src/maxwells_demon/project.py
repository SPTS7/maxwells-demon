from pathlib import Path

from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.model.config import DemonConfig


class NotAProject(Exception):
    pass


class Project:
    def __init__(self, root: Path, config: DemonConfig):
        self.root = root
        self.config = config
        # Set by init_project when the pre-commit hook could not be installed.
        self.hook_warning: str | None = None

    @classmethod
    def find(cls, start: Path) -> "Project":
        start = Path(start).resolve()
        for d in [start, *start.parents]:
            cfg = d / ".demon" / "config.yaml"
            if cfg.is_file():
                return cls(d, DemonConfig(**read_yaml(cfg)))
        raise NotAProject(f"no .demon/config.yaml found at or above {start}")

    @property
    def studies_dir(self) -> Path:
        return self.root / "studies"

    @property
    def claims_dir(self) -> Path:
        return self.root / "claims"

    @property
    def decisions_dir(self) -> Path:
        return self.root / "decisions"

    @property
    def store_dir(self) -> Path:
        return self.root / self.config.store

    def study_dir(self, study_id: str) -> Path:
        return self.studies_dir / study_id
