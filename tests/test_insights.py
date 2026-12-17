import calendar
from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend import public_data
from backend.main import create_app
from backend.public_data import rainfall_anomaly
from ml.inference import Engine

LUDHIANA = {"state": "Punjab", "district": "Ludhiana", "season": "Rabi"}


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(Engine.load(online=False), today=lambda: date(2026, 12, 8))) as api:
        yield api


def test_district_map_uses_reported_production_and_area(client):
    catalog = client.get("/api/map/catalog").json()
    assert catalog["years"] == list(range(1997, 2025))
    assert len(catalog["districts"]) == 735
    boundaries = client.get("/api/map/boundaries").json()
    assert {item["id"] for item in boundaries["features"]} == {item["id"] for item in catalog["districts"]}
    data = client.get("/api/map/yields", params={"crop": "Wheat", "year": 2024, "level": "state"}).json()
    district = data["districts"]["lgd-36"]
    assert district["yield_t_ha"] == pytest.approx(district["production_t"] / district["area_ha"])
    reported_zero = data["districts"]["lgd-21"]
    assert (reported_zero["area_ha"], reported_zero["production_t"], reported_zero["yield_t_ha"]) == (91, 0, 0)
    assert len(data["leaders"]) == 10
    assert client.get("/api/map/yields", params={"crop": "absent", "year": 2024}).status_code == 404


def test_anomaly_requires_same_complete_months_and_twenty_years():
    rows = [(year, month, 20, 40, 31, calendar.monthrange(year, month)[1])
            for year in range(2006, 2026) for month in (1, 2)]
    observed = {f"202601{day:02}": 1.2 for day in range(1, 32)}
    observed["20260201"] = 7
    estimate = rainfall_anomaly(rows, observed, 2026, 2)
    assert estimate["months"] == [1]
    assert estimate["normal_mm"] == 31
    assert estimate["percent"] == pytest.approx(20)
    assert estimate["band"] == "amber"
    assert rainfall_anomaly(rows[2:], observed, 2026, 2) is None


def test_climate_soil_weather_and_risk_degrade_without_network(client):
    climate = client.get("/api/insights/climate", params=LUDHIANA).json()
    assert len(climate["monthly"]) == 12 and climate["anomaly"] is None
    assert climate["season_months"] == [10, 11, 12, 1, 2, 3]
    weather = client.get("/api/insights/weather", params=LUDHIANA).json()
    assert weather["days"] == [] and weather["advice"] is None
    assert not weather.get("retry_in_browser")
    soil = client.get("/api/insights/soil", params={**LUDHIANA, "crop": "wheat"}).json()
    assert {item["field"] for item in soil["metrics"]} == {"n", "p", "k", "ph", "organic_carbon"}
    assert next(item for item in soil["metrics"] if item["field"] == "organic_carbon")["value"] > 0
    assert next(item for item in soil["metrics"] if item["field"] == "n")["value"] is None
    assert soil["fertilizer"]["n"] == 95
    risk = client.get("/api/insights/risk", params={**LUDHIANA, "crop": "wheat"}).json()
    assert risk["score"] is None and risk["volatility_pct"] > 0
    assert "anomaly_unavailable" in risk["reasons"]
    ndvi = client.get("/api/insights/ndvi", params=LUDHIANA).json()
    assert ndvi["points"] == []


def test_weather_allows_browser_retry_when_provider_fails(client, monkeypatch):
    district = client.app.state.engine.district_for("Punjab", "Ludhiana")

    def unavailable(*args, **kwargs):
        raise TimeoutError("Provider unavailable")

    monkeypatch.setattr(public_data, "read_json", unavailable)
    forecast = public_data.weather(district, online=True)
    assert forecast["days"] == [] and forecast["retry_in_browser"] is True


def test_calendar_rotation_and_similar_districts(client):
    calendar = client.get("/api/insights/calendar", params={**LUDHIANA, "crop": "wheat"}).json()
    assert [row["stage"] for row in calendar["stages"]] == ["sowing", "growing", "harvest"]
    assert calendar["scope"] == "state_crop"
    peers = client.get("/api/insights/similar", params=LUDHIANA).json()["districts"]
    assert len(peers) == 3 and all(peer["id"] != "lgd-36" for peer in peers)
    rotation = client.post("/api/insights/rotation", json={**LUDHIANA, "previous_crop": "wheat"}).json()
    assert rotation["season"] == "Zaid"
    assert all(item["crop"]["id"] != "wheat" for item in rotation["recommendations"])


def test_market_profit_uses_real_quotes_and_a_dated_msp_fallback(client):
    response = client.post("/api/insights/profit", json={**LUDHIANA, "crop": "wheat", "cost_per_ha": 24000, "area": 2.5})
    assert response.status_code == 200, response.text
    wheat = next(item for item in response.json()["crops"] if item["crop"]["id"] == "wheat")
    assert wheat["price"]["kind"] == "msp" and wheat["price"]["inr_per_quintal"] == 2610
    assert len(wheat["trend"]) == 12
    assert any(point["inr_per_quintal"] is not None and point["count"] > 0 for point in wheat["trend"])
    assert wheat["net_profit_per_ha"] == pytest.approx(wheat["yield_t_ha"] * 26100 - 24000)


def test_simulation_reuses_the_same_model_and_validates_slider_limits(client):
    body = {**LUDHIANA, "crop": "wheat", "area": 2.5}
    neutral = client.post("/api/insights/simulate", json=body).json()
    assert neutral["baseline"] == neutral["scenario"]
    changed = client.post("/api/insights/simulate", json={
        **body, "rainfall_change_pct": -30, "temperature_change_c": 3, "irrigated": False,
    }).json()
    assert changed["baseline"] == neutral["baseline"]
    assert changed["scenario"]["yield_t_ha"] != pytest.approx(neutral["scenario"]["yield_t_ha"])
    assert changed["scenario"]["total_tonnes"] == pytest.approx(2.5 * changed["scenario"]["yield_t_ha"])
    assert client.post("/api/insights/simulate", json={**body, "rainfall_change_pct": 31}).status_code == 422
