from pathlib import Path

from maxwells_demon.frontmatter import read_yaml
from maxwells_demon.model.config import DemonConfig


class NotAProject(Exception):
    pass


class ConfigError(Exception):
    """.demon/config.yaml exists but cannot be read or validated."""


class Project:
    def __init__(self, root: Path, config: DemonConfig):
        self.root = root
        self.config = config
        # Set by init_project when the pre-commit hook could not be installed.
        self.hook_warning: str | None = None
        # Set by init_project: the identity the init commit was authored as.
        self.first_author: str | None = None

    @classmethod
    def find(cls, start: Path) -> "Project":
        start = Path(start).resolve()
        for d in [start, *start.parents]:
            cfg = d / ".demon" / "config.yaml"
            if cfg.is_file():
                try:
                    data = read_yaml(cfg)
                    if not isinstance(data, dict):
                        raise ValueError("not a mapping")
                    return cls(d, DemonConfig(**data))
                except Exception as e:  # YAML or validation error: report, never a traceback
                    raise ConfigError(f"malformed {cfg}: {' '.join(str(e).split())}") from e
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
    def literature_dir(self) -> Path:
        return self.root / "literature"

    @property
    def store_dir(self) -> Path:
        return self.root / self.config.store

    def study_dir(self, study_id: str) -> Path:
        return self.studies_dir / study_id
