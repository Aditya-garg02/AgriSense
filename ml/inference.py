"""Serving logic shared by the web API and model checks."""

import math

import joblib
import pandas as pd

from ml.climate import CLIMATE_FIELDS, NASA_SOURCE, PowerCache, monthly_normals, seasonal_values
from ml.crops import CROPS, crop_id, price_for, sowing_window
from ml.data import IRRIGATION_SOURCE, SOIL_FIELDS, SOIL_SOURCE, TEXTURE_SOURCE
from ml.locations import key, state_name
from ml.paths import ARTIFACT_VERSION, BUNDLE
from ml.ranking import rank_with_priors
from ml.yield_estimator import tonnes

UNITS = {
    "temperature": "°C", "humidity": "%", "rainfall": "mm", "annual_rainfall": "mm",
    "n": "kg/ha", "p": "kg/ha", "k": "kg/ha", "irrigation": "fraction",
}


class DataUnavailable(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def crop_summary(ident):
    crop = CROPS[ident]
    return {"id": ident, "name": crop.name, "hindi": crop.hindi, "icon": crop.icon}


def district_summary(district):
    return {
        "id": district.id, "district": district.name, "state": district.state,
        "latitude": district.latitude, "longitude": district.longitude,
    }


def condition(value, source, method, estimated=False, **extra):
    return {"value": value, "source": source, "method": method, "estimated": estimated, **extra}


class Engine:
    def __init__(self, bundle, climate, *, online=True):
        if bundle["schema"] != ARTIFACT_VERSION:
            raise ValueError("The model bundle schema is outdated. Run python train.py to rebuild it.")
        self.model_id = bundle["model_id"]
        self.registry = bundle["registry"]
        self.climate = climate
        self.soils = bundle["soils"]
        self.irrigation = bundle["irrigation"]
        self.priors = bundle["priors"]
        self.history = bundle["history"]
        self.ranker = bundle["ranker"]
        self.estimator = bundle["yield_model"]
        self.interval = bundle["interval"]
        self.metrics = bundle["metrics"]
        self.online = online
        collections = {}
        for district in self.registry.districts.values():
            collections.setdefault(district.state, []).append(district)
        self.states = {state: sorted(districts, key=lambda d: d.name)
                       for state, districts in sorted(collections.items())}

    @classmethod
    def load(cls, path=BUNDLE, *, online=True):
        # The artifact is built locally by the training CLI.
        return cls(joblib.load(path), PowerCache(), online=online)

    def districts_for(self, state):
        canonical = key(state_name(state))
        for name, districts in self.states.items():
            if key(name) == canonical:
                return districts
        raise DataUnavailable("unknown_state", "Choose a state from the available list.")

    def district_for(self, state, district):
        districts = self.districts_for(state)
        by_id = self.registry.districts.get(district)
        if by_id and by_id.state == districts[0].state:
            return by_id
        ident, _ = self.registry.match(state, district)
        if ident:
            return self.registry.districts[ident]
        raise DataUnavailable("unknown_district", "Choose a district from the list for the selected state.")

    def available_crops(self, district, season, year):
        return [
            crop_summary(ident) for ident in sorted(CROPS, key=lambda crop: CROPS[crop].name)
            if self.forecast_season(district, ident, season, year)
        ]

    def forecast_season(self, district, ident, season, year):
        if self.history.supported(district.id, ident, season, year):
            return season
        if self.history.supported(district.id, ident, "Whole Year", year):
            return "Whole Year"
        return None

    def profile(self, district, season, year, overrides, *, selected_season=False):
        series = self.climate.get(district.latitude, district.longitude, year, online=self.online)
        monthly = monthly_normals(series, year)
        farm_season = season if season != "Whole Year" else "Kharif"
        weather = seasonal_values(monthly, season)
        soil = self.soils.profile(district.id, year)
        irrigation = self.irrigation.profile(district.id, season, year)
        detected = {}
        for field in CLIMATE_FIELDS:
            value = weather[field]
            detected[field] = condition(value, NASA_SOURCE, "climatology" if value is not None else "unavailable")
        for field in (*SOIL_FIELDS, "soil_type"):
            source = TEXTURE_SOURCE if field == "soil_type" else SOIL_SOURCE
            detected[field] = soil.get(field, condition(None, source, "unavailable"))
        detected["irrigation"] = condition(irrigation, IRRIGATION_SOURCE, "historical_share" if irrigation is not None
                                           else "unavailable", estimated=irrigation is not None)
        detected["season"] = condition(season, "Season calendar (India)", "override" if selected_season else "calendar")
        detected["year"] = condition(year, "Current year (India)", "calendar")
        for field, value in overrides.items():
            detected[field] = condition(value, "Entered by you", "override")
        detected = {field: {**info, "unit": UNITS.get(field)} for field, info in detected.items()}
        return {
            "location": district_summary(district), "season": season, "year": year,
            "conditions": detected, "history_through": self.history.last_year,
            "available_crops": self.available_crops(district, farm_season, year),
            "climate": {
                "monthly": monthly, "source": NASA_SOURCE,
                "start_year": min((month["first_year"] for month in monthly), default=None),
                "end_year": max((month["last_year"] for month in monthly), default=None),
            },
        }

    @staticmethod
    def _values(profile):
        return {field: condition["value"] for field, condition in profile["conditions"].items()}

    def recommend(self, district, profile, limit=5):
        values = self._values(profile)
        if any(values[field] is None for field in ("temperature", "annual_rainfall")):
            return [], "climate_unavailable"
        values["state"] = district.state
        probabilities = self.ranker.predict_proba(pd.DataFrame([values]))[0]
        ranked = rank_with_priors(self.ranker.classes_, probabilities, values, self.priors)
        return [
            {"crop": crop_summary(crop), "confidence_pct": round(score * 100, 2),
             "explanations": reasons, "sowing_window": sowing_window(crop, district.state, profile["season"])}
            for crop, score, reasons in ranked[:limit]
        ], None if ranked else "no_suitable_crops"

    def predict(self, district, profile, area, crop, overrides):
        year = profile["year"]
        season = profile["season"]
        forecast_season = self.forecast_season(district, crop, season, year)
        if forecast_season is None:
            return None
        values = self._values(profile if forecast_season == season else
                              self.profile(district, forecast_season, year, overrides))
        values.update(state=district.state, district=district.id, crop=crop, log_area=math.log1p(area))
        values.update(self.history.as_of(district.id, crop, year))
        row = pd.DataFrame([values])
        prediction = float(self.estimator.predict_log(row)[0])
        width = self.interval["by_crop"].get(crop, self.interval["pooled"])
        lower, per_ha, upper = map(float, tonnes(pd.Series([prediction - width, prediction, prediction + width])))
        trend = self.history.trend(district.id, crop, forecast_season, year)
        average = sum(point["yield_t_ha"] for point in trend) / len(trend) if trend else None
        price = price_for(crop, season, year)
        contributions = [
            {"feature": name, "log_yield": amount,
             "direction": "increased" if amount > 0 else "decreased" if amount < 0 else "neutral"}
            for name, amount in self.estimator.contributions(row)
        ]
        return {
            "crop": crop_summary(crop), "season": forecast_season, "area_ha": area,
            "yield_t_ha": per_ha, "total_tonnes": per_ha * area,
            "interval": {"lower_t_ha": lower, "upper_t_ha": upper, "coverage": self.interval["coverage"]},
            "historical_t_ha": average, "trend": trend, "price": price,
            "gross_revenue_inr": per_ha * area * 10 * price["inr_per_quintal"] if price else None,
            "shap": contributions,
        }

    def predict_crops(self, district, profile, area, crop, overrides):
        if crop:
            ident = crop_id(crop)
            if ident is None:
                raise DataUnavailable("unknown_crop", "Choose a crop from the available list.")
            candidates = [ident]
        else:
            ranked, reason = self.recommend(district, profile, 3)
            if reason:
                return [], [], reason
            candidates = [item["crop"]["id"] for item in ranked]
        forecasts, unavailable = [], []
        for ident in candidates:
            result = self.predict(district, profile, area, ident, overrides)
            if result:
                forecasts.append(result)
            else:
                unavailable.append(crop_summary(ident))
        return forecasts, unavailable, None if forecasts else "no_local_yield"
