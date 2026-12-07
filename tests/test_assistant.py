"""Tests the tool-use loop with fake AI services, so no account or key is needed."""

import copy
from datetime import datetime
from pathlib import Path

from app.assistant import BedrockAssistant, GeminiAssistant
from app.main import create_app
from app.swedavia import STOCKHOLM, SwedaviaClient

FIXTURE = Path(__file__).parent / "fixtures" / "arrivals_arn_real.json"
NOW = datetime(2026, 11, 25, 15, 0, tzinfo=STOCKHOLM)
LOOKUP = {"airport": "ARN", "direction": "arrivals", "date": "2026-11-25",
          "city": "London", "not_a_real_argument": 1}


def swedavia():
    return SwedaviaClient(None, fixture_file=FIXTURE)


# ── Gemini ───────────────────────────────────────────────────────────

class FakeResponse:
    def __init__(self, data, status=200):
        self.data, self.status_code, self.text = data, status, str(data)

    def json(self):
        return self.data


class FakeGemini:
    """First asks for the function, then answers with text – like the real API."""

    def __init__(self, status=200):
        self.requests = []
        self.status = status

    def __call__(self, url, json, timeout, headers):
        self.requests.append(copy.deepcopy(json))  # copy: the loop keeps adding to contents
        if len(self.requests) == 1:
            parts = [{"functionCall": {"name": "get_flights", "args": LOOKUP}, "thoughtSignature": "abc"}]
        else:
            parts = [{"text": "Thinking...", "thought": True}, {"text": "Two flights from London land tonight."}]
        return FakeResponse({"candidates": [{"content": {"role": "model", "parts": parts}}]}, self.status)


def test_gemini_sends_flight_data_back_to_the_model():
    fake = FakeGemini()
    answer, lookups = GeminiAssistant("key", swedavia(), "test-model", post=fake).ask("London?", now=NOW)

    assert answer == "Two flights from London land tonight."   # thoughts are not shown
    assert lookups[0]["city"] == "London"
    second = fake.requests[1]["contents"]
    assert second[1]["parts"][0]["thoughtSignature"] == "abc"   # model turn sent back unchanged
    flights = second[2]["parts"][0]["functionResponse"]["response"]["flights"]
    assert flights and all("london" in f["from"].lower() for f in flights)
    assert "2026-11-25" in fake.requests[0]["systemInstruction"]["parts"][0]["text"]


def test_gemini_quota_error_is_friendly():
    import pytest
    from app.assistant import AIError

    with pytest.raises(AIError, match="quota"):
        GeminiAssistant("key", swedavia(), "m", post=FakeGemini(status=429)).ask("hi", now=NOW)


def test_gemini_falls_back_when_the_model_is_overloaded():
    real = FakeGemini()
    used = []

    def post(url, **kwargs):
        used.append(url.split("/models/")[1].split(":")[0])
        if "busy-model" in url:
            return FakeResponse({"error": {"code": 503}}, 503)
        return real(url, **kwargs)

    assistant = GeminiAssistant("key", swedavia(), "busy-model, backup-model", post=post, sleep=lambda s: None)
    answer, _ = assistant.ask("London?", now=NOW)

    assert answer == "Two flights from London land tonight."
    assert used[:3] == ["busy-model", "busy-model", "backup-model"]   # retried once, then fallback


# ── Bedrock ──────────────────────────────────────────────────────────

class FakeBedrock:
    def __init__(self):
        self.calls = []

    def converse(self, **request):
        self.calls.append(copy.deepcopy(request))
        if len(self.calls) == 1:
            return {"stopReason": "tool_use", "output": {"message": {"role": "assistant", "content": [
                {"toolUse": {"toolUseId": "t1", "name": "get_flights", "input": LOOKUP}}]}}}
        return {"stopReason": "end_turn", "output": {"message": {"role": "assistant", "content": [
            {"text": "Two flights from London land tonight."}]}}}


def test_bedrock_sends_flight_data_back_to_the_model():
    assistant = BedrockAssistant(FakeBedrock(), swedavia(), "test-model")
    answer, lookups = assistant.ask("London?", now=NOW)

    assert answer == "Two flights from London land tonight."
    result = assistant.bedrock.calls[1]["messages"][-1]["content"][0]["toolResult"]
    assert result["status"] == "success"


# ── Web server ───────────────────────────────────────────────────────

def web():
    return create_app(assistant=GeminiAssistant("key", swedavia(), "m", post=FakeGemini())).test_client()


def test_api_validates_and_rate_limits():
    client = web()
    assert client.post("/api/ask", json={"question": ""}).status_code == 400
    assert client.post("/api/ask", json={"question": "x" * 301}).status_code == 400

    codes = [client.post("/api/ask", json={"question": "London?"}).status_code for _ in range(7)]
    assert codes[6] == 429


def test_page_and_health():
    client = web()
    assert b"FlightAsk" in client.get("/").data
    assert client.get("/health").json == {"status": "ok"}
