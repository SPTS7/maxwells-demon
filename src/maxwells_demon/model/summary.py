from datetime import date
from typing import Literal

from pydantic import BaseModel

from maxwells_demon.model.ref import RefIds


class Summary(BaseModel):
    key: str
    ids: RefIds = RefIds()
    type: Literal["empirical", "review", "theory", "numerical", "preprint"]
    read: Literal["full-text", "abstract-only"]
    summarized: date
