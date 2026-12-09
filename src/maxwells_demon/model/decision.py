import datetime
from typing import Literal

from pydantic import BaseModel


class Decision(BaseModel):
    id: str
    date: datetime.date
    status: Literal["open", "decided", "superseded"] = "open"
    outcome: str | None = None
