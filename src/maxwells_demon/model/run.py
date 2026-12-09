from pydantic import BaseModel, Field


class RunMetadata(BaseModel):
    run_id: str
    study: str
    mode: str
    command: list[str]
    params: dict = Field(default_factory=dict)
    seed: int | None = None
    commit: str
    dirty: bool
    env_hash: str
    lock_hash: str | None = None
    amendments: list[str] = Field(default_factory=list)
    cache_key: str
    cache_hit_of: str | None = None
    started: str
    finished: str
    exit_code: int
    outputs: dict[str, str] = Field(default_factory=dict)
    stored_only: list[str] = Field(default_factory=list)
