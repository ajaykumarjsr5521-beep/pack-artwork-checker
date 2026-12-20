"""Calls Google's Gemini API over HTTP to read the text on an artwork image.

Kept deliberately small: one function to build the request, one to send it with retries,
and Pydantic to check the answer has the shape we expect.
"""

import base64
import json
import time

import httpx
from pydantic import ValidationError

from app.extraction.schema import ClaimMeaning, Extraction

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY_STATUS = {429, 500, 502, 503, 504}

EXTRACT_PROMPT = """You are reading the text printed on a cosmetics pack artwork.
The image shows a FRONT panel and a BACK panel side by side.

Copy the text EXACTLY as printed, letter for letter. Do NOT correct spelling mistakes,
do NOT fill in anything that is not printed, and use null or [] for anything missing.

Return only JSON with these keys:
- product_name: {text, panel, text_height_px}; the product name only, without the brand logo or brand name
- variant: the line under the product name, or null
- claims: list of marketing claims / bullet points
- net_quantity: list of {text, panel, text_height_px}, one item for every place a net quantity is printed
- mrp: {text, panel, text_height_px} for the MRP line, e.g. "MRP Rs 649.00", or null
- tax_inclusive_text: the "inclusive of all taxes" text if printed, else null
- batch_label, batch_no: the batch label as printed (e.g. "Batch No.") and its value
- mfg_date: manufacturing date value as printed
- expiry_label, expiry_date: the expiry label as printed (e.g. "Use before", "Expiry") and its value
- manufacturer_name, manufacturer_address: only from a "Manufactured by" line
- marketed_by: the full "Marketed by" line, if any
- licence_no: manufacturing licence number
- customer_care_email, customer_care_phone
- ingredients: list of ingredient names in printed order
- ingredients_text_height_px: height of the ingredient list letters
- headings: list of section headings exactly as printed (e.g. "DIRECTIONS")
- directions, caution: the text under those headings
- other_text: list of any other text

panel is "FRONT" or "BACK". text_height_px is the approximate height in pixels of the capital
letters in this image; it is used to compare text sizes, so be consistent between items."""

CLAIM_PROMPT = """A cosmetics pack makes this claim: "{claim}"
The approved claims for this product are: {approved}
Does the pack's claim say the same thing as one approved claim, just in different words?
It must not promise more (stronger, faster, medical, guaranteed). Return only JSON:
{{"same_meaning": true or false, "matches": the approved claim or null, "reason": short reason}}"""


class ExtractionError(Exception):
    """The model could not be reached or did not return usable data."""


class _Overloaded(Exception):
    """A model stayed busy (429/5xx or network errors) through all its retries."""


class GeminiExtractor:
    def __init__(
        self,
        api_key: str,
        model: str,
        client: httpx.Client | None = None,
        max_attempts: int = 4,
        sleep=time.sleep,
        thinking_level: str = "",
        fallback_models: list[str] | None = None,
    ):
        if not api_key:
            raise ExtractionError("GEMINI_API_KEY is not set")
        self.api_key = api_key
        self.model_name = model
        # Tried in order only when the main model stays overloaded (429/5xx) after its retries.
        self.fallback_models = [m for m in (fallback_models or []) if m and m != model]
        self.last_model = model  # the model that actually answered the last call
        self.thinking_level = thinking_level
        self.last_usage: dict = {}  # token counts of the last call, for the cost estimate
        # Reading an image can take a while when the service is busy: allow 2 minutes per answer.
        self.client = client or httpx.Client(timeout=httpx.Timeout(120.0, connect=10.0))
        self.max_attempts = max_attempts
        self.sleep = sleep

    # ---- public methods -------------------------------------------------
    def extract(self, image: bytes, mime_type: str = "image/png") -> Extraction:
        parts: list[dict] = [
            {"text": EXTRACT_PROMPT},
            {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(image).decode()}},
        ]
        data = self._ask_for_json(parts)
        try:
            return Extraction.model_validate(data)
        except ValidationError as e:
            raise ExtractionError(f"Model answer had the wrong shape: {e.errors()[:3]}") from e

    def same_meaning(self, claim: str, approved: list[str]) -> ClaimMeaning:
        prompt = CLAIM_PROMPT.format(claim=claim, approved=json.dumps(approved))
        data = self._ask_for_json([{"text": prompt}])
        try:
            return ClaimMeaning.model_validate(data)
        except ValidationError as e:
            raise ExtractionError(f"Model answer had the wrong shape: {e.errors()[:3]}") from e

    # ---- HTTP with retries and fallback models -----------------------------
    def _ask_for_json(self, parts: list[dict]) -> dict:
        errors = []
        for model in [self.model_name, *self.fallback_models]:
            try:
                data = self._ask_model(model, parts)
            except _Overloaded as e:
                errors.append(f"{model}: {e}")
                continue  # this model is busy: try the next one
            self.last_model = model
            return data
        raise ExtractionError("Gemini is overloaded; " + " | ".join(errors))

    def _ask_model(self, model: str, parts: list[dict]) -> dict:
        # Ask for JSON only. Temperature stays at the model's default: Google advises against
        # lowering it on Gemini 3 models (it can cause looping).
        config: dict = {"responseMimeType": "application/json"}
        if self.thinking_level:
            config["thinkingConfig"] = {"thinkingLevel": self.thinking_level}
        body = {"contents": [{"parts": parts}], "generationConfig": config}
        last_error, retry_after = "", ""
        for attempt in range(1, self.max_attempts + 1):
            try:
                resp = self.client.post(
                    API_URL.format(model=model),
                    headers={"x-goog-api-key": self.api_key},  # key in a header, never in the URL
                    json=body,
                )
            except httpx.HTTPError as e:  # timeout, connection reset, DNS...
                last_error = f"network error: {e}"
            else:
                if resp.status_code == 200:
                    payload = resp.json()
                    usage = payload.get("usageMetadata") or {}
                    self.last_usage = {
                        k: usage.get(k)
                        for k in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount", "totalTokenCount")
                    }
                    return self._parse(payload)
                last_error = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if resp.status_code not in RETRY_STATUS:
                    # A 400 or 403 will not fix itself: no retry, no fallback.
                    raise ExtractionError(f"Gemini request failed: {last_error}")
                retry_after = resp.headers.get("retry-after", "")
            if attempt < self.max_attempts:
                # Exponential backoff (2s, 4s, 8s), or the server's own Retry-After if it gives one.
                wait = float(retry_after) if retry_after.isdigit() else 2.0**attempt
                self.sleep(min(wait, 30.0))
            retry_after = ""
        raise _Overloaded(f"failed after {self.max_attempts} attempts: {last_error}")

    @staticmethod
    def _parse(payload: dict) -> dict:
        try:
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as e:
            raise ExtractionError("Model returned no text (possibly blocked)") from e
        text = text.strip()
        if text.startswith("```"):  # tolerate ```json fences
            text = text.strip("`").removeprefix("json").strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise ExtractionError("Model returned text that is not valid JSON") from e


def get_extractor():
    """The extractor the app uses. None when no key is configured: checks then fail with a clear message."""
    from app.config import settings

    if not settings.gemini_api_key:
        return None
    return GeminiExtractor(
        settings.gemini_api_key,
        settings.gemini_model,
        thinking_level=settings.gemini_thinking_level,
        fallback_models=[m.strip() for m in settings.gemini_fallback_models.split(",")],
    )
