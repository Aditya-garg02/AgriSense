from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from ml.inference import Engine


@pytest.fixture(scope="module")
def client():
    engine = Engine.load(online=False)
    with TestClient(create_app(engine, today=lambda: date(2026, 12, 8))) as api:
        yield api


def test_dashboard_root_with_and_without_a_frontend_build(client, tmp_path):
    engine = client.app.state.engine
    with TestClient(create_app(engine, frontend=tmp_path)) as api:
        response = api.get("/")
        assert response.status_code == 503
        assert response.headers["content-type"].startswith("text/html")
        assert "python run.py" in response.text
        assert api.get("/health").json()["model_ready"] is True

    (tmp_path / "index.html").write_text("<h1>AgriSense frontend</h1>", encoding="utf-8")
    with TestClient(create_app(engine, frontend=tmp_path)) as api:
        response = api.get("/")
        assert response.status_code == 200
        assert "AgriSense frontend" in response.text


def test_health_location_lists_and_profile(client):
    assert client.get("/health").json()["model_ready"] is True
    assert "Punjab" in client.get("/api/states").json()["states"]
    locations = client.get("/api/districts", params={"state": "punjab"}).json()["districts"]
    district = next(place for place in locations if place["district"] == "Ludhiana")
    response = client.get("/api/district-profile", params={"state": "Punjab", "district": district["id"]})
    assert response.status_code == 200
    profile = response.json()
    assert profile["season"] == "Rabi" and profile["year"] == 2026
    assert len(profile["climate"]["monthly"]) == 12
    assert profile["conditions"]["n"]["unit"] == "kg/ha"
    location = client.post("/api/locate", json={"latitude": 30.901, "longitude": 75.857})
    assert location.status_code == 200
    assert location.json()["district"] == "Ludhiana"


def test_model_sanity_for_desert_winter(client):
    response = client.post("/api/recommend", json={"state": "Rajasthan", "district": "Jaisalmer", "season": "Rabi"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["profile"]["conditions"]["annual_rainfall"]["value"] < 400
    assert payload["recommendations"]
    assert len(payload["recommendations"]) <= 5
    assert all(result["crop"]["id"] != "rice" for result in payload["recommendations"])


def test_yield_override_explanation_interval_and_tonnes(client):
    response = client.post("/api/predict-yield", json={
        "state": "Punjab", "district": "Ludhiana", "crop": "Wheat", "area": 2.5,
        "season": "Rabi", "overrides": {"ph": 6.5, "soil_type": "Loamy", "irrigation": 1},
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["profile"]["conditions"]["ph"]["method"] == "override"
    prediction = payload["predictions"][0]
    assert prediction["yield_t_ha"] == pytest.approx(prediction["total_tonnes"] / 2.5)
    assert 0 < prediction["interval"]["lower_t_ha"] <= prediction["yield_t_ha"] <= prediction["interval"]["upper_t_ha"]
    assert 1 <= len(prediction["trend"]) <= 10
    assert len(prediction["shap"]) == 5
    assert prediction["gross_revenue_inr"] == pytest.approx(prediction["total_tonnes"] * 10 * 2610)


def test_yield_without_crop_uses_recommendations(client):
    location = {"state": "Madhya Pradesh", "district": "Sehore", "season": "Rabi"}
    recommendations = client.post("/api/recommend", json=location).json()["recommendations"]
    response = client.post("/api/predict-yield", json={**location, "area": 1.5}).json()
    top_three = {match["crop"]["id"] for match in recommendations[:3]}
    actual = {item["crop"]["id"] for item in response["predictions"]}
    skipped = {item["id"] for item in response["unavailable_crops"]}
    assert actual
    assert actual | skipped == top_three
    assert not actual & skipped


def test_validates_input_and_exposes_unavailable_history(client):
    response = client.post("/api/predict-yield", json={
        "state": "Punjab", "district": "Ludhiana", "area": 0, "overrides": {"humidity": 101},
    })
    assert response.status_code == 422
    assert {problem["field"] for problem in response.json()["error"]["fields"]} == {"area", "overrides.humidity"}
    response = client.get("/api/district-profile", params={"state": "Punjab", "district": "Jaisalmer"})
    assert response.status_code == 404 and response.json()["error"]["code"] == "unknown_district"
    response = client.post("/api/predict-yield", json={
        "state": "Punjab", "district": "Ludhiana", "crop": "mesta", "area": 1, "season": "Rabi",
    })
    assert response.json()["notice"] == "no_local_yield"
    assert response.json()["predictions"] == []
