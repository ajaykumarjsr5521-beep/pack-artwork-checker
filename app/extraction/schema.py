"""The structured fields the vision model must return for one artwork image.

The model only READS the text. It never decides pass or fail: the rule engine does that.
"""
from typing import Literal

from pydantic import BaseModel

Panel = Literal["FRONT", "BACK"]


class SizedText(BaseModel):
    text: str
    panel: Panel | None = None
    # Approximate height of the capital letters, in pixels of the image. Used for rule 2.1.
    text_height_px: float | None = None


class Extraction(BaseModel):
    product_name: SizedText | None = None
    variant: str | None = None
    claims: list[str] = []                 # bullet points / marketing lines
    net_quantity: list[SizedText] = []     # every place the net quantity is printed
    mrp: SizedText | None = None           # e.g. "MRP Rs 649.00"
    tax_inclusive_text: str | None = None  # e.g. "(Inclusive of all taxes)"
    batch_label: str | None = None         # the label as printed, e.g. "Batch No."
    batch_no: str | None = None
    mfg_date: str | None = None
    expiry_label: str | None = None        # e.g. "Use before" or "Expiry"
    expiry_date: str | None = None
    manufacturer_name: str | None = None
    manufacturer_address: str | None = None
    marketed_by: str | None = None         # a marketer is NOT the manufacturer
    licence_no: str | None = None
    customer_care_email: str | None = None
    customer_care_phone: str | None = None
    ingredients: list[str] = []
    ingredients_text_height_px: float | None = None
    headings: list[str] = []               # section headings exactly as printed
    directions: str | None = None
    caution: str | None = None
    other_text: list[str] = []             # any other text on the pack


class ClaimMeaning(BaseModel):
    """Answer to: does this claim say the same thing as one of the approved claims? (rule 3.1)"""
    same_meaning: bool
    matches: str | None = None
    reason: str = ""
