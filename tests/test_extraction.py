import json

import httpx
import pytest

from app.extraction.gemini import ExtractionError, GeminiExtractor


def gemini_reply(obj) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(obj)}]}}]}


def make(handler, attempts=3):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeminiExtractor("test-key", "test-model", client=client, max_attempts=attempts, sleep=lambda s: None)


def test_reads_valid_answer_and_sends_key_in_header():
    seen = {}

    def handler(request):
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["url"] = str(request.url)
        return httpx.Response(
            200, json=gemini_reply({"product_name": {"text": "Red Vine Face Serum"}, "ingredients": ["Aqua"]})
        )

    ex = make(handler).extract(b"png-bytes")
    assert ex.product_name.text == "Red Vine Face Serum"
    assert ex.ingredients == ["Aqua"]
    assert seen["key"] == "test-key" and "test-key" not in seen["url"]


def test_records_token_usage_and_thinking_level():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        reply = gemini_reply({"claims": []})
        reply["usageMetadata"] = {"promptTokenCount": 1500, "candidatesTokenCount": 700, "totalTokenCount": 2200}
        return httpx.Response(200, json=reply)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    ex = GeminiExtractor("k", "m", client=client, thinking_level="low")
    ex.extract(b"x")
    assert seen["body"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}
    assert ex.last_usage["promptTokenCount"] == 1500


def test_retries_on_503_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(503, text="overloaded")
        return httpx.Response(200, json=gemini_reply({"claims": ["Soap free"]}))

    assert make(handler).extract(b"x").claims == ["Soap free"]
    assert len(calls) == 3


def test_does_not_retry_on_400():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(400, text="bad request")

    with pytest.raises(ExtractionError):
        make(handler).extract(b"x")
    assert len(calls) == 1


def test_invalid_json_is_a_clear_error():
    def handler(request):
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "not json"}]}}]})

    with pytest.raises(ExtractionError, match="not valid JSON"):
        make(handler).extract(b"x")


def test_wrong_shape_is_a_clear_error():
    def handler(request):
        return httpx.Response(200, json=gemini_reply({"ingredients": "Aqua, Glycerin"}))  # should be a list

    with pytest.raises(ExtractionError, match="wrong shape"):
        make(handler).extract(b"x")


def test_missing_key_is_refused():
    with pytest.raises(ExtractionError, match="GEMINI_API_KEY"):
        GeminiExtractor("", "m")


def test_waits_as_long_as_retry_after_says():
    waits = []
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "7"}, text="slow down")
        return httpx.Response(200, json=gemini_reply({"claims": []}))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    GeminiExtractor("k", "m", client=client, sleep=waits.append).extract(b"x")
    assert waits == [7.0]


def test_falls_back_to_next_model_when_main_model_stays_busy():
    seen = []

    def handler(request):
        seen.append(request.url.path.split("/")[-1])
        if "main-model" in request.url.path:
            return httpx.Response(503, text="high demand")
        return httpx.Response(200, json=gemini_reply({"claims": ["Soap free"]}))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    ex = GeminiExtractor("k", "main-model", client=client, sleep=lambda s: None, fallback_models=["backup-model"])
    assert ex.extract(b"x").claims == ["Soap free"]
    assert ex.last_model == "backup-model"
    assert seen.count("main-model:generateContent") == 4 and seen[-1] == "backup-model:generateContent"


def test_no_fallback_for_a_bad_request():
    seen = []

    def handler(request):
        seen.append(1)
        return httpx.Response(400, text="bad")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    ex = GeminiExtractor("k", "m", client=client, sleep=lambda s: None, fallback_models=["backup"])
    with pytest.raises(ExtractionError):
        ex.extract(b"x")
    assert len(seen) == 1


def test_overloaded_everywhere_is_a_clear_error():
    def handler(request):
        return httpx.Response(503, text="high demand")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    ex = GeminiExtractor("k", "m", client=client, sleep=lambda s: None, fallback_models=["backup"])
    with pytest.raises(ExtractionError, match="overloaded"):
        ex.extract(b"x")
