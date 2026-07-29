import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CheckoutStatusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    checked_out: bool
    checked_out_by: uuid.UUID | None = None
    checked_out_by_email: str | None = None
    checked_out_at: datetime | None = None
    source: str | None = None
    is_mine: bool = False
