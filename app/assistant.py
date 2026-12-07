"""The AI part: a language model that answers flight questions.

The model cannot see live data by itself. It gets one tool, get_flights. When a question
needs data, the model asks for the tool, our code calls the Swedavia API, and the result
is sent back so the model can write the answer. This is called "tool use" (Google calls
it "function calling").

Two AI providers are supported, chosen with AI_PROVIDER:
  gemini  – Google Gemini API (default)
  bedrock – AWS Bedrock Converse API
"""

import logging
import os
import time
from datetime import datetime

import requests

from .swedavia import AIRPORTS, STOCKHOLM, find_flights

MAX_TOOL_ROUNDS = 4  # stop runaway loops
log = logging.getLogger("flightask")

TOOL_NAME = "get_flights"
TOOL_DESCRIPTION = (
    "Get live arrivals or departures for one Swedish Swedavia airport on one day. "
    "Times in the result are Swedish local time (HH:MM). Use the optional filters to "
    "narrow the list, for example city for flights from/to a city."
)
TOOL_PARAMETERS = {
    "type": "object",
    "properties": {
        "airport": {"type": "string", "enum": list(AIRPORTS),
                    "description": "IATA code of the Swedavia airport."},
        "direction": {"type": "string", "enum": ["arrivals", "departures"]},
        "date": {"type": "string", "description": "Day in YYYY-MM-DD."},
        "city": {"type": "string",
                 "description": "Only flights from (arrivals) or to (departures) this city, in English, e.g. 'London'."},
        "flight_number": {"type": "string", "description": "e.g. SK532"},
        "airline": {"type": "string", "description": "Part of the airline name, e.g. 'SAS'."},
        "time_from": {"type": "string", "description": "Earliest scheduled time, HH:MM."},
        "time_to": {"type": "string", "description": "Latest scheduled time, HH:MM."},
    },
    "required": ["airport", "direction", "date"],
}

GIVE_UP = "Sorry, that question needed too many lookups. Try asking something more specific."


class AIError(Exception):
    """A problem with the AI provider, with a message that is safe to show."""


def system_prompt(now):
    airports = ", ".join(f"{code} = {name}" for code, name in AIRPORTS.items())
    return (
        "You are FlightAsk, a helpful assistant for travellers at Swedish airports. "
        f"Right now it is {now:%A %Y-%m-%d %H:%M} Swedish time. "
        f"The airports you have data for: {airports}. "
        "Always use the get_flights tool for questions about flights - never guess times, gates or statuses. "
        "'Tonight' means 18:00-23:59, 'this morning' 05:00-11:59, 'now' means from the current time. "
        "If the question is not about flights at these airports, say briefly what you can help with. "
        "Answer in the same language as the question. Keep it short and use plain text "
        "(lines starting with '- ' for lists, no markdown headings, bold or tables). "
        "Mention the estimated time when it differs from the scheduled time."
    )


def run_tool(swedavia, args):
    """Run get_flights with only the arguments it knows, whatever the model sends."""
    allowed = {key: value for key, value in (args or {}).items() if key in TOOL_PARAMETERS["properties"]}
    return find_flights(swedavia, **allowed)


# ── Google Gemini ────────────────────────────────────────────────────

class GeminiAssistant:
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, api_key, swedavia_client, model, post=requests.post, sleep=time.sleep):
        self.api_key = api_key
        self.swedavia = swedavia_client
        # "model-a,model-b": model-b is a fallback when model-a is overloaded
        self.models = [m.strip() for m in model.split(",") if m.strip()]
        self.post = post    # replaceable in tests
        self.sleep = sleep

    def ask(self, question, now=None):
        """Answer one question. Returns (answer_text, list_of_tool_calls_made)."""
        now = now or datetime.now(STOCKHOLM)
        contents = [{"role": "user", "parts": [{"text": question}]}]
        tool_calls = []

        for _ in range(MAX_TOOL_ROUNDS):
            content = self._generate(now, contents)
            contents.append(content)  # send the model's turn back unchanged (incl. thought signatures)
            calls = [part["functionCall"] for part in content.get("parts", []) if "functionCall" in part]

            if not calls:
                text = "".join(part.get("text", "") for part in content.get("parts", [])
                               if not part.get("thought")).strip()
                return text, tool_calls

            # The model asked for data: run every call and send the results back.
            answers = []
            for call in calls:
                tool_calls.append(call.get("args") or {})
                data = run_tool(self.swedavia, call.get("args"))
                answers.append({"functionResponse": {"name": call.get("name", TOOL_NAME), "response": data}})
            contents.append({"role": "user", "parts": answers})

        return GIVE_UP, tool_calls

    def _generate(self, now, contents):
        """Try each model in turn. 'Overloaded' (500/503) is retried once; 'quota used up' (429)
        goes straight to the next model, since every model has its own free quota."""
        response = None
        for model in self.models:
            for attempt in range(2):
                response = self._call(model, now, contents)
                if response is not None and response.status_code not in (429, 500, 503):
                    return self._content(response)
                code = response.status_code if response is not None else "network error"
                log.warning("Gemini %s: %s (attempt %d)", model, code, attempt + 1)
                if response is not None and response.status_code == 429:
                    break
                if attempt == 0:
                    self.sleep(1.5)
        if response is not None and response.status_code == 429:
            raise AIError("The AI service's free quota is used up. Try again later.")
        raise AIError("The AI service is overloaded right now. Try again in a minute.")

    def _call(self, model, now, contents):
        body = {
            "systemInstruction": {"parts": [{"text": system_prompt(now)}]},
            "contents": contents,
            "tools": [{"functionDeclarations": [
                {"name": TOOL_NAME, "description": TOOL_DESCRIPTION, "parameters": TOOL_PARAMETERS}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 2048},
        }
        try:
            return self.post(self.URL.format(model=model), json=body, timeout=30,
                             headers={"x-goog-api-key": self.api_key})
        except requests.RequestException as exc:
            log.warning("Gemini %s network error: %s", model, type(exc).__name__)
            return None  # treated like "overloaded": retry, then the next model

    @staticmethod
    def _content(response):
        if response.status_code >= 400:
            log.warning("Gemini error %s: %s", response.status_code, response.text[:500])
            raise AIError(f"The AI service answered with error {response.status_code}.")

        candidates = response.json().get("candidates") or []
        if not candidates or "content" not in candidates[0]:
            raise AIError("The AI service gave no answer.")
        return candidates[0]["content"]


# ── AWS Bedrock ──────────────────────────────────────────────────────

class BedrockAssistant:
    def __init__(self, bedrock_client, swedavia_client, model_id):
        self.bedrock = bedrock_client
        self.swedavia = swedavia_client
        self.model_id = model_id

    def ask(self, question, now=None):
        now = now or datetime.now(STOCKHOLM)
        messages = [{"role": "user", "content": [{"text": question}]}]
        tool = {"toolSpec": {"name": TOOL_NAME, "description": TOOL_DESCRIPTION,
                             "inputSchema": {"json": TOOL_PARAMETERS}}}
        tool_calls = []

        for _ in range(MAX_TOOL_ROUNDS):
            response = self.bedrock.converse(
                modelId=self.model_id,
                system=[{"text": system_prompt(now)}],
                messages=messages,
                toolConfig={"tools": [tool]},
                inferenceConfig={"maxTokens": 700, "temperature": 0.2},
            )
            message = response["output"]["message"]
            messages.append(message)

            if response.get("stopReason") != "tool_use":
                return "".join(block.get("text", "") for block in message["content"]).strip(), tool_calls

            results = []
            for block in message["content"]:
                if "toolUse" not in block:
                    continue
                use = block["toolUse"]
                tool_calls.append(use.get("input") or {})
                data = run_tool(self.swedavia, use.get("input"))
                results.append({"toolResult": {
                    "toolUseId": use["toolUseId"],
                    "content": [{"json": data}],
                    "status": "error" if "error" in data else "success",
                }})
            messages.append({"role": "user", "content": results})

        return GIVE_UP, tool_calls


# ── Choosing the provider from environment variables ─────────────────

def _secret(name):
    """Read a secret from the environment, or from SSM Parameter Store via NAME_PARAM."""
    value = os.environ.get(name)
    param = os.environ.get(f"{name}_PARAM")
    if not value and param:
        import boto3  # only needed on the server

        ssm = boto3.client("ssm", region_name=os.environ.get("AWS_REGION", "eu-north-1"))
        value = ssm.get_parameter(Name=param, WithDecryption=True)["Parameter"]["Value"]
    if not value:
        raise RuntimeError(f"Missing {name} (or {name}_PARAM).")
    return value


def assistant_from_env(swedavia_client):
    provider = os.environ.get("AI_PROVIDER", "gemini")
    if provider == "bedrock":
        import boto3

        region = os.environ.get("AWS_REGION", "eu-north-1")
        model_id = os.environ.get("BEDROCK_MODEL_ID", "eu.amazon.nova-lite-v1:0")
        return BedrockAssistant(boto3.client("bedrock-runtime", region_name=region), swedavia_client, model_id)

    model = os.environ.get("GEMINI_MODEL", "gemini-flash-lite-latest,gemini-flash-latest")
    return GeminiAssistant(_secret("GEMINI_API_KEY"), swedavia_client, model)
