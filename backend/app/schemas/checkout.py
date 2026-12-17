from pydantic import BaseModel, Field
from typing import Literal
class CheckoutCreate(BaseModel):
    amount_minor: int = Field(gt=0, le=100_000_000)
    currency: str = Field(default="BRL", min_length=3, max_length=3, pattern="^[A-Z]{3}$")
    description: str = Field(default="", max_length=255)
class PaymentCreate(BaseModel):
    outcome: Literal["approved", "declined"]
