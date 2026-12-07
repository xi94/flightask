from pathlib import Path

from app.swedavia import SwedaviaClient, find_flights, to_local

FIXTURE = Path(__file__).parent / "fixtures" / "arrivals_arn_real.json"
client = SwedaviaClient(api_key=None, fixture_file=FIXTURE)


def test_utc_is_converted_to_swedish_time():
    assert to_local("2026-11-25T16:25:00Z") == "17:25"   # winter, CET = UTC+1
    assert to_local("2026-07-01T16:25:00Z") == "18:25"   # summer, CEST = UTC+2


def test_deleted_flights_are_removed():
    result = find_flights(client, "ARN", "arrivals", "2026-11-25")
    assert result["matching_flights"] == 279 - 46
    assert all(f.get("status") != "Deleted" for f in result["flights"])


def test_city_filter():
    result = find_flights(client, "ARN", "arrivals", "2026-11-25", city="london")
    assert result["matching_flights"] > 0
    assert all("london" in f["from"].lower() for f in result["flights"])


def test_time_window_and_sorting():
    result = find_flights(client, "ARN", "arrivals", "2026-11-25", time_from="18:00", time_to="23:59")
    times = [f["scheduled"] for f in result["flights"]]
    assert times == sorted(times)
    assert all("18:00" <= t <= "23:59" for t in times)


def test_result_is_capped_for_the_ai():
    result = find_flights(client, "ARN", "arrivals", "2026-11-25")
    assert result["shown"] == 40 and len(result["flights"]) == 40


def test_bad_input_gives_error_not_exception():
    assert "error" in find_flights(client, "XXX", "arrivals", "2026-11-25")
    assert "error" in find_flights(client, "ARN", "sideways", "2026-11-25")
    assert "error" in find_flights(client, "ARN", "arrivals", "tomorrow")
