"""Client for Swedavia's FlightInfo API v2, plus filtering into a small, AI-friendly format.

The API has one endpoint per airport, direction and day:
    GET https://api.swedavia.se/flightinfo/v2/{airport}/arrivals/{date}
    GET https://api.swedavia.se/flightinfo/v2/{airport}/departures/{date}
"""

import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

BASE_URL = "https://api.swedavia.se/flightinfo/v2"
STOCKHOLM = ZoneInfo("Europe/Stockholm")

# The ten Swedavia airports (IATA code -> name).
AIRPORTS = {
    "ARN": "Stockholm Arlanda",
    "BMA": "Stockholm Bromma",
    "GOT": "Göteborg Landvetter",
    "MMX": "Malmö",
    "LLA": "Luleå",
    "UME": "Umeå",
    "OSD": "Åre Östersund",
    "VBY": "Visby",
    "RNB": "Ronneby",
    "KRN": "Kiruna",
}

# Never send more than this many flights to the AI model (keeps answers fast and cheap).
MAX_FLIGHTS = 40


class SwedaviaError(Exception):
    """A problem talking to the Swedavia API, with a message that is safe to show."""


class SwedaviaClient:
    def __init__(self, api_key, fixture_file=None, timeout=10):
        self.api_key = api_key
        self.fixture_file = fixture_file  # offline mode for tests and local development
        self.timeout = timeout

    def flights(self, airport, direction, date):
        """Return the raw list of flights for one airport, direction and day."""
        if self.fixture_file:
            with open(self.fixture_file, encoding="utf-8") as f:
                return json.load(f).get("flights", [])

        url = f"{BASE_URL}/{airport}/{direction}/{date}"
        try:
            response = requests.get(
                url,
                headers={"Ocp-Apim-Subscription-Key": self.api_key, "Accept": "application/json"},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise SwedaviaError("Could not reach the Swedavia API.") from exc

        if response.status_code == 401:
            raise SwedaviaError("The Swedavia API key is not valid.")
        if response.status_code in (403, 429):
            raise SwedaviaError("The Swedavia API quota is used up. Try again later.")
        if response.status_code >= 400:
            raise SwedaviaError(f"The Swedavia API answered with error {response.status_code}.")
        if response.status_code == 204 or not response.text.strip():
            return []  # no flights that day
        return response.json().get("flights", [])


def to_local(utc_text):
    """'2026-11-25T16:25:00Z' -> '17:25' in Swedish time (CET/CEST)."""
    if not utc_text:
        return None
    utc = datetime.fromisoformat(utc_text.replace("Z", "+00:00"))
    return utc.astimezone(STOCKHOLM).strftime("%H:%M")


def compact(flight, direction):
    """Keep only the fields a traveller cares about."""
    times = flight.get("arrivalTime" if direction == "arrivals" else "departureTime") or {}
    status = flight.get("locationAndStatus") or {}
    airline = flight.get("airlineOperator") or {}
    if direction == "arrivals":
        other = flight.get("departureAirportEnglish") or flight.get("departureAirportSwedish")
    else:
        other = flight.get("arrivalAirportEnglish") or flight.get("arrivalAirportSwedish")

    item = {
        "flight": flight.get("flightId"),
        "airline": airline.get("name"),
        "from" if direction == "arrivals" else "to": other,
        "scheduled": to_local(times.get("scheduledUtc")),
        "estimated": to_local(times.get("estimatedUtc")),
        "actual": to_local(times.get("actualUtc")),
        "status": status.get("flightLegStatusEnglish"),
        "terminal": status.get("terminal"),
        "gate": status.get("gate"),
        "baggage_belt": (flight.get("baggage") or {}).get("baggageClaimUnit"),
        "remarks": [r.get("text") for r in flight.get("remarksEnglish") or [] if r.get("text")],
    }
    # Drop empty fields so the AI gets less noise.
    return {key: value for key, value in item.items() if value not in (None, "", [])}


def find_flights(client, airport, direction, date, city=None, flight_number=None,
                 airline=None, time_from=None, time_to=None):
    """Fetch flights and filter them. This is the function the AI model can call as a tool."""
    airport = (airport or "").upper()
    if airport not in AIRPORTS:
        return {"error": f"Unknown airport '{airport}'. Use one of: {', '.join(AIRPORTS)}."}
    if direction not in ("arrivals", "departures"):
        return {"error": "direction must be 'arrivals' or 'departures'."}
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except (TypeError, ValueError):
        return {"error": "date must be YYYY-MM-DD."}

    try:
        raw = client.flights(airport, direction, date)
    except SwedaviaError as exc:
        return {"error": str(exc)}

    result = []
    for flight in raw:
        item = compact(flight, direction)
        if item.get("status") == "Deleted":
            continue  # cancelled from the schedule, the API still lists them
        other = (item.get("from") or item.get("to") or "").lower()
        if city and city.lower() not in other:
            continue
        if flight_number and flight_number.replace(" ", "").upper() != (item.get("flight") or "").upper():
            continue
        if airline and airline.lower() not in (item.get("airline") or "").lower():
            continue
        scheduled = item.get("scheduled") or ""
        if time_from and scheduled < time_from:
            continue
        if time_to and scheduled > time_to:
            continue
        result.append(item)

    result.sort(key=lambda item: item.get("scheduled") or "")
    return {
        "airport": f"{airport} ({AIRPORTS[airport]})",
        "direction": direction,
        "date": date,
        "matching_flights": len(result),
        "shown": min(len(result), MAX_FLIGHTS),
        "flights": result[:MAX_FLIGHTS],
    }


def client_from_env():
    """Build the client from environment variables (key from env, SSM or a fixture file)."""
    fixture = os.environ.get("SWEDAVIA_FIXTURE")
    key = os.environ.get("SWEDAVIA_API_KEY")
    param = os.environ.get("SWEDAVIA_API_KEY_PARAM")
    if not key and param and not fixture:
        import boto3  # only needed on the server

        ssm = boto3.client("ssm", region_name=os.environ.get("AWS_REGION", "eu-north-1"))
        key = ssm.get_parameter(Name=param, WithDecryption=True)["Parameter"]["Value"]
    if not key and not fixture:
        raise RuntimeError("No Swedavia API key: set SWEDAVIA_API_KEY or SWEDAVIA_API_KEY_PARAM.")
    return SwedaviaClient(key, fixture_file=fixture)
