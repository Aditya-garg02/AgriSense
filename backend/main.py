"""FastAPI application and production single-origin frontend."""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.cache import ExpiringCache
from backend.insights import register_insights
from backend.observations import Observations
from backend.schemas import LocationRequest, Name, RecommendationRequest, Season, YieldRequest
from ml.climate import detected_season, india_today
from ml.inference import DataUnavailable, Engine, district_summary
from ml.paths import BUNDLE, ROOT

logger = logging.getLogger(__name__)


class ModelUnavailable(Exception):
    pass


def create_app(engine=None, *, today=india_today, frontend=None):
    @asynccontextmanager
    async def lifespan(app):
        app.state.engine = engine
        app.state.cache = ExpiringCache()
        if app.state.engine is None:
            try:
                app.state.engine = Engine.load(online=os.getenv("AGRISENSE_OFFLINE") != "1")
            except (OSError, ValueError, ImportError, KeyError):
                logger.exception("Could not load the AgriSense model from %s", BUNDLE)
        app.state.observations = Observations(app.state.engine) if app.state.engine is not None else None
        yield

    api = FastAPI(
        title="AgriSense", version="1.0",
        description="District-level crop recommendation and yield outlooks for India.",
        lifespan=lifespan,
    )
    origins = os.getenv("AGRISENSE_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    api.add_middleware(
        CORSMiddleware, allow_origins=[value.strip() for value in origins.split(",") if value.strip()],
        allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
    )
    api.add_middleware(GZipMiddleware, minimum_size=1500)

    @api.exception_handler(RequestValidationError)
    async def invalid_request(_request, exc):
        issues = [{"field": ".".join(map(str, error["loc"][1:])), "message": error["msg"]}
                  for error in exc.errors()]
        return JSONResponse(status_code=422, content={"error": {
            "code": "validation_error", "message": "Check the highlighted inputs.", "fields": issues,
        }})

    @api.exception_handler(DataUnavailable)
    async def missing_data(_request, exc):
        return JSONResponse(status_code=404, content={"error": {"code": exc.code, "message": str(exc)}})

    @api.exception_handler(ModelUnavailable)
    async def missing_model(_request, _exc):
        return JSONResponse(status_code=503, content={"error": {
            "code": "model_unavailable", "message": "Models are unavailable. Run python train.py to build them.",
        }})

    def service(request):
        current = request.app.state.engine
        if current is None:
            raise ModelUnavailable
        return current

    def get_profile(request, state, district, season=None, overrides=None):
        current = service(request)
        selected = current.district_for(state, district)
        date = today()
        effective_season = season or detected_season(date.month)
        overrides = overrides or {}
        cache_key = ("profile", selected.id, date.year, effective_season, season is not None, tuple(sorted(overrides.items())))
        profile = request.app.state.cache.get_or_compute(
            cache_key, lambda: current.profile(selected, effective_season, date.year, overrides, selected_season=season is not None),
        )
        return current, selected, profile, cache_key

    @api.get("/health")
    def health(request: Request):
        current = request.app.state.engine
        if current is None:
            return JSONResponse(status_code=503, content={"status": "unavailable", "model_ready": False})
        return {"status": "ok", "model_ready": True, "model_id": current.model_id,
                "apy_through": current.history.last_year}

    @api.get("/api/states")
    def states(request: Request, response: Response):
        response.headers["Cache-Control"] = "public, max-age=3600"
        return {"states": list(service(request).states)}

    @api.get("/api/districts")
    def districts(request: Request, response: Response, state: Name = Query()):
        response.headers["Cache-Control"] = "public, max-age=3600"
        matches = service(request).districts_for(state)
        return {"state": matches[0].state, "districts": [district_summary(district) for district in matches]}

    @api.get("/api/district-profile")
    def district_profile(request: Request, response: Response, state: Name = Query(),
                         district: Name = Query(), season: Season | None = None):
        response.headers["Cache-Control"] = "public, max-age=300"
        return get_profile(request, state, district, season)[2]

    @api.post("/api/recommend")
    def recommend(payload: RecommendationRequest, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        current, district, profile, profile_key = get_profile(
            request, payload.state, payload.district, payload.season, payload.overrides.model_dump(exclude_none=True),
        )
        recommendations, notice = request.app.state.cache.get_or_compute(
            ("recommend", profile_key), lambda: current.recommend(district, profile),
        )
        return {"profile": profile, "area_ha": payload.area, "recommendations": recommendations, "notice": notice}

    @api.post("/api/predict-yield")
    def predict_yield(payload: YieldRequest, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        overrides = payload.overrides.model_dump(exclude_none=True)
        current, district, profile, profile_key = get_profile(
            request, payload.state, payload.district, payload.season, overrides,
        )
        forecasts, unavailable, notice = request.app.state.cache.get_or_compute(
            ("yield", profile_key, payload.crop, payload.area),
            lambda: current.predict_crops(district, profile, payload.area, payload.crop, overrides),
        )
        return {"profile": profile, "area_ha": payload.area, "predictions": forecasts,
                "unavailable_crops": unavailable, "notice": notice}

    @api.post("/api/locate")
    def locate(payload: LocationRequest, request: Request, response: Response):
        response.headers["Cache-Control"] = "no-store"
        district = service(request).registry.locate(payload.latitude, payload.longitude)
        if district is None:
            raise DataUnavailable("location_not_mapped", "This location could not be matched to a mapped district in India.")
        return district_summary(district)

    register_insights(api, get_profile, service, today)
    build = ROOT / "frontend" / "dist" if frontend is None else frontend
    if (build / "index.html").is_file():
        api.mount("/", StaticFiles(directory=build, html=True), name="frontend")
    else:
        @api.get("/", include_in_schema=False, response_class=HTMLResponse, status_code=503)
        def dashboard_setup():
            return """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AgriSense dashboard setup</title>
<main>
  <h1>Build the AgriSense dashboard</h1>
  <p>Run <code>python run.py</code> from the project folder to build the dashboard and start the server.</p>
  <p><a href="docs">Open the API documentation</a></p>
</main>
</html>"""
    return api


app = create_app()
