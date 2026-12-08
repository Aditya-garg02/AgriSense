"""District exploration, live observations and planning scenarios."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import Field

from backend import public_data
from backend.agronomy import NEXT_SEASON, calendar_plan, rotate, soil_report
from backend.market import Market
from backend.schemas import Name, RecommendationRequest, Season
from ml.crops import crop_id
from ml.inference import DataUnavailable, crop_summary


class Scenario(RecommendationRequest):
    crop: Name
    rainfall_change_pct: float = Field(0, ge=-30, le=30)
    temperature_change_c: float = Field(0, ge=0, le=3)
    irrigated: bool | None = None


class ProfitRequest(RecommendationRequest):
    crop: Name | None = None
    cost_per_ha: float | None = Field(None, ge=0, le=10_000_000)


class RotationRequest(RecommendationRequest):
    previous_crop: Name


def required_crop(name):
    ident = crop_id(name)
    if ident is None:
        raise DataUnavailable("unknown_crop", "Choose a crop from the list.")
    return ident


def register_insights(app, get_profile, service, today):
    router = APIRouter(prefix="/api", tags=["District insights"])
    lookup = Market()

    def cached(request, namespace, *parts, calculate):
        return request.app.state.cache.get_or_compute((namespace, *parts), calculate)

    def observe(request):
        service(request)
        return request.app.state.observations

    def context(request, state, district, season=None, overrides=None):
        engine, place, profile, cache_key = get_profile(request, state, district, season, overrides)
        return engine, place, profile, cache_key

    def climate_for(request, engine, place, profile):
        day = today()
        return cached(request, "insights-climate", place.id, profile["season"], day,
                      calculate=lambda: public_data.climate_profile(engine, place, profile, day, engine.online))

    @router.get("/map/catalog")
    def map_catalog(request: Request):
        return cached(request, "map-catalog", calculate=observe(request).catalog)

    @router.get("/map/boundaries")
    def map_boundaries(request: Request):
        return Response(observe(request).geojson, media_type="application/geo+json",
                        headers={"Cache-Control": "public, max-age=86400"})

    @router.get("/map/yields")
    def map_yields(request: Request, response: Response, crop: Name = Query(),
                   year: Annotated[int, Query(ge=1900, le=2150)] = 2024,
                   level: Literal["district", "state"] = "district"):
        ident = required_crop(crop)
        source = observe(request)
        response.headers["Cache-Control"] = "public, max-age=1800"
        return cached(request, "map-yield", ident, year, level, calculate=lambda: source.map_year(ident, year, level))

    @router.get("/insights/climate")
    def climate(request: Request, state: Name = Query(), district: Name = Query(), season: Season | None = None):
        engine, place, profile, _ = context(request, state, district, season)
        return climate_for(request, engine, place, profile)

    @router.get("/insights/weather")
    def weather(request: Request, state: Name = Query(), district: Name = Query()):
        engine = service(request)
        place = engine.district_for(state, district)
        return cached(request, "weather", place.id, today(),
                      calculate=lambda: public_data.weather(place, engine.online))

    @router.get("/insights/calendar")
    def calendar(request: Request, state: Name = Query(), district: Name = Query(),
                 crop: Name = Query(), season: Season | None = None):
        ident = required_crop(crop)
        _, place, profile, _ = context(request, state, district, season)
        return calendar_plan(ident, place.state, profile["season"], today())

    @router.get("/insights/soil")
    def soil(request: Request, state: Name = Query(), district: Name = Query(),
             crop: Name = Query(), season: Season | None = None):
        ident = required_crop(crop)
        _, place, profile, cache_key = context(request, state, district, season)
        return cached(request, "soil-insights", cache_key, ident,
                      calculate=lambda: soil_report(observe(request), place, profile, ident))

    @router.get("/insights/risk")
    def risk(request: Request, state: Name = Query(), district: Name = Query(),
             crop: Name = Query(), season: Season | None = None):
        ident = required_crop(crop)
        engine, place, profile, cache_key = context(request, state, district, season)

        def calculate():
            conditions = climate_for(request, engine, place, profile)
            anomaly = conditions["anomaly"]["percent"] if conditions["anomaly"] else None
            return observe(request).risk(place, ident, profile["season"], anomaly)

        return cached(request, "risk", cache_key, ident, today(), calculate=calculate)

    @router.get("/insights/similar")
    def similar(request: Request, state: Name = Query(), district: Name = Query(), season: Season | None = None):
        _, place, profile, cache_key = context(request, state, district, season)
        return {"districts": cached(request, "similar", cache_key, calculate=lambda: observe(request).peers(
            place, profile["season"], profile["year"],
        ))}

    @router.get("/insights/ndvi")
    def ndvi(request: Request, state: Name = Query(), district: Name = Query()):
        engine = service(request)
        place = engine.district_for(state, district)
        return cached(request, "ndvi", place.id, today(),
                      calculate=lambda: public_data.vegetation(place, engine.online))

    @router.post("/insights/profit")
    def profit(payload: ProfitRequest, request: Request):
        overrides = payload.overrides.model_dump(exclude_none=True)
        engine, place, profile, cache_key = context(request, payload.state, payload.district, payload.season, overrides)
        desired = required_crop(payload.crop) if payload.crop else None
        area = payload.area or 1.0

        def opportunities():
            ranked, notice = engine.recommend(place, profile, limit=5)
            crops = [item["crop"]["id"] for item in ranked]
            if desired and desired not in crops:
                crops.append(desired)
            records = []
            for ident in crops:
                forecast = engine.predict(place, profile, area, ident, overrides)
                estimate = lookup.prices(place, ident, profile["season"], today())
                yield_rate = forecast["yield_t_ha"] if forecast else None
                price = estimate["price"]
                revenue = yield_rate * 10 * price["inr_per_quintal"] if yield_rate is not None and price else None
                records.append({**estimate, "yield_t_ha": yield_rate, "gross_per_ha": revenue})
            return records, notice

        records, notice = cached(request, "profit", cache_key, desired, area, today(), calculate=opportunities)
        results = [{**item, "net_profit_per_ha": (
            item["gross_per_ha"] - payload.cost_per_ha
            if item["gross_per_ha"] is not None and payload.cost_per_ha is not None else None
        )} for item in records]
        if payload.cost_per_ha is not None:
            results.sort(key=lambda row: (row["net_profit_per_ha"] is None, -(row["net_profit_per_ha"] or 0)))
        return {"crops": results, "area_ha": area, "notice": notice}

    @router.post("/insights/simulate")
    def simulate(payload: Scenario, request: Request):
        overrides = payload.overrides.model_dump(exclude_none=True)
        ident = required_crop(payload.crop)
        engine, place, profile, cache_key = context(request, payload.state, payload.district, payload.season, overrides)
        season = engine.forecast_season(place, ident, profile["season"], profile["year"])
        area = payload.area or 1.0

        def calculate():
            response = {"crop": crop_summary(ident), "area_ha": area, "baseline": None, "scenario": None,
                        "notice": "no_local_yield"}
            if not season:
                return response
            baseline = profile if season == profile["season"] else engine.profile(place, season, profile["year"], overrides)
            values = engine._values(baseline)
            rain, heat = values["rainfall"], values["temperature"]
            if (rain is None and payload.rainfall_change_pct) or (heat is None and payload.temperature_change_c):
                return {**response, "notice": "climate_unavailable"}
            modified = dict(overrides)
            if rain is not None and payload.rainfall_change_pct:
                delta = rain * payload.rainfall_change_pct / 100
                modified["rainfall"] = max(0, rain + delta)
                if values["annual_rainfall"] is not None:
                    modified["annual_rainfall"] = max(0, values["annual_rainfall"] + delta)
            if heat is not None and payload.temperature_change_c:
                modified["temperature"] = heat + payload.temperature_change_c
            if payload.irrigated is not None:
                modified["irrigation"] = float(payload.irrigated)
            alternative = {**baseline, "conditions": {
                **baseline["conditions"], **{key: {"value": value} for key, value in modified.items()},
            }}
            original = engine.predict(place, baseline, area, ident, overrides)
            moved = engine.predict(place, alternative, area, ident, modified)

            def summary(item):
                return {key: item[key] for key in ("yield_t_ha", "total_tonnes", "interval")}

            return {**response, "baseline": summary(original), "scenario": summary(moved), "notice": None}

        return cached(request, "simulate", cache_key, ident, area, payload.rainfall_change_pct,
                      payload.temperature_change_c, payload.irrigated, calculate=calculate)

    @router.post("/insights/rotation")
    def rotation(payload: RotationRequest, request: Request):
        previous = required_crop(payload.previous_crop)
        _, _, profile, _ = context(request, payload.state, payload.district, payload.season)
        following = NEXT_SEASON[profile["season"]]
        engine, place, next_profile, cache_key = context(request, payload.state, payload.district, following)
        return cached(request, "rotation", cache_key, previous,
                      calculate=lambda: rotate(engine, place, next_profile, previous))

    app.include_router(router)
