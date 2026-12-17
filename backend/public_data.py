"""Read-only provider clients for seasonal outlooks and planning context."""

import calendar
import json
import logging
import math
import statistics
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ml.climate import SEASONS, cell_for

logger = logging.getLogger(__name__)

WEATHER_URL = "https://open-meteo.com/en/docs"
POWER_URL = "https://power.larc.nasa.gov/docs/services/api/temporal/daily/"
MODIS_URL = "https://modis.ornl.gov/data/modis_webservice.html"
FORECAST_FIELDS = {
    "weather_code": "code",
    "temperature_2m_min": "minimum_c",
    "temperature_2m_max": "maximum_c",
    "precipitation_sum": "rain_mm",
    "precipitation_probability_max": "rain_probability",
}


def read_json(url, params=None, *, body=None, timeout=8):
    if params:
        url += "?" + urlencode(params)
    headers = {"Accept": "application/json", "User-Agent": "AgriSense/1.0"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = Request(url, headers=headers, data=json.dumps(body).encode() if body is not None else None)
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def finite(value, lower, upper):
    return isinstance(value, (int, float)) and math.isfinite(value) and lower <= value <= upper


def weather(district, online):
    output = {"days": [], "advice": None, "source": "Open-Meteo", "source_url": WEATHER_URL}
    if not online or not district.has_coordinates:
        return output
    try:
        data = read_json("https://api.open-meteo.com/v1/forecast", {
            "latitude": district.latitude, "longitude": district.longitude,
            "daily": ",".join(FORECAST_FIELDS), "forecast_days": 7, "timezone": "Asia/Kolkata",
        })["daily"]
        days = [{"date": day, **{target: data[field][index] for field, target in FORECAST_FIELDS.items()}}
                for index, day in enumerate(data["time"][:7])]
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        logger.warning("Open-Meteo forecast request failed: %s", error)
        days = []
    if not days:
        return {**output, "retry_in_browser": True}

    rain = next((day for day in days if finite(day["rain_mm"], 15, 2000)), None)
    hot = next((day for day in days if finite(day["maximum_c"], 38, 70)), None)
    if rain:
        advice = {"code": "delay_before_rain", "date": rain["date"], "value": rain["rain_mm"]}
    elif hot:
        advice = {"code": "heat_check", "date": hot["date"], "value": hot["maximum_c"]}
    elif not any(day["rain_mm"] is None for day in days):
        advice = {"code": "check_field_moisture"}
    else:
        advice = None
    return {**output, "days": days, "advice": advice}


def rainfall_anomaly(series, daily, year, last_complete_month):
    """Compare the same complete calendar months with each of 20 prior years."""
    totals = defaultdict(list)
    for stamp, value in daily.items():
        if len(stamp) == 8 and stamp[:4] == str(year) and finite(value, 0, 2000):
            totals[int(stamp[4:6])].append(value)
    history = {(y, month): amount for y, month, _, _, amount, _ in series}
    months = [month for month in range(1, last_complete_month + 1)
              if len(totals[month]) == calendar.monthrange(year, month)[1]
              and all((y, month) in history for y in range(year - 20, year))]
    if not months:
        return None
    current = sum(sum(totals[month]) for month in months)
    normal = statistics.mean(sum(history[(y, month)] for month in months) for y in range(year - 20, year))
    if normal <= 0:
        return None
    pct = (current - normal) / normal * 100
    return {
        "percent": pct, "observed_mm": current, "normal_mm": normal, "months": months,
        "normal_start_year": year - 20, "normal_end_year": year - 1, "year": year,
        "band": "red" if abs(pct) >= 25 else "amber" if abs(pct) >= 10 else "green",
        "source_url": POWER_URL,
    }


def climate_profile(engine, district, profile, today, online):
    result = {**profile["climate"], "season": profile["season"], "season_months": SEASONS[profile["season"]],
              "anomaly": None}
    if not (district.has_coordinates and online and today.month > 1):
        return result
    cell = cell_for(district.latitude, district.longitude)
    _, _, series = engine.climate.read(cell)
    if not series:
        return result
    last_date = today.replace(day=1) - timedelta(days=1)
    try:
        daily = read_json("https://power.larc.nasa.gov/api/temporal/daily/point", {
            "parameters": "PRECTOTCORR", "community": "AG", "format": "JSON",
            "latitude": cell[0] / 2, "longitude": cell[1] * 0.625,
            "start": f"{today.year}0101", "end": last_date.strftime("%Y%m%d"),
        })["properties"]["parameter"]["PRECTOTCORR"]
        return {**result, "anomaly": rainfall_anomaly(series, daily, today.year, last_date.month)}
    except (OSError, ValueError, KeyError, TypeError):
        return result


def vegetation(district, online):
    result = {"points": [], "source": "NASA MODIS MOD13Q1 / ORNL DAAC", "source_url": MODIS_URL,
              "scope": "centroid_pixels"}
    if not online or not district.has_coordinates:
        return result
    base = "https://modis.ornl.gov/rst/api/v1/MOD13Q1"
    coords = {"latitude": district.latitude, "longitude": district.longitude}
    try:
        dates = read_json(base + "/dates", coords)["dates"][-8:]
        if not dates:
            return result
        data = read_json(base + "/subset", {
            **coords, "band": "250m_16_days_NDVI", "startDate": dates[0]["modis_date"],
            "endDate": dates[-1]["modis_date"], "kmAboveBelow": 1, "kmLeftRight": 1,
        })
        points = []
        for raster in data["subset"]:
            valid = [value * 0.0001 for value in raster["data"] if finite(value, -2000, 10000)]
            if valid:
                stamp = date.fromisoformat(raster["calendar_date"]).isoformat()
                points.append({"date": stamp, "ndvi": statistics.mean(valid), "pixels": len(valid)})
        return {**result, "points": points}
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return result
