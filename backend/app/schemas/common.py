from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, PlainSerializer

# Money is stored as Decimal; JSON output uses plain numbers for the frontend.
Money = Annotated[Decimal, PlainSerializer(lambda v: float(v), return_type=float, when_used="json")]
OptMoney = Annotated[
    Decimal | None, PlainSerializer(lambda v: None if v is None else float(v), return_type=float | None, when_used="json")
]

BillingCycle = Literal["weekly", "monthly", "quarterly", "yearly"]
SubStatus = Literal["active", "paused", "cancelled"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)
