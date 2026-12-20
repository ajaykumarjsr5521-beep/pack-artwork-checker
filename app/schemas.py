"""Shapes of the JSON the API sends back."""

from pydantic import BaseModel, ConfigDict


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    variant: str
    net_quantity: str
    mrp_inr: float
    ingredients: list[str]
    approved_claims: list[str]
