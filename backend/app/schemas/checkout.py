from typing import Literal

from pydantic import BaseModel, Field


class CheckoutCreate(BaseModel):
    amount_minor: int = Field(gt=0, le=100_000_000)
    currency: str = Field(default="BRL", min_length=3, max_length=3, pattern="^[A-Z]{3}$")
    description: str = Field(default="", max_length=255)


class PaymentCreate(BaseModel):
    outcome: Literal["approved", "declined"]


class MerchantCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: str = Field(
        min_length=6,
        max_length=255,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )


class WebhookEndpointCreate(BaseModel):
    url: str = Field(min_length=8, max_length=500, pattern=r"^https?://[^\s]+$")
