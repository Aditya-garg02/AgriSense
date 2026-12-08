"""NASA POWER meteorological normals and a persistent grid-cell cache."""

import argparse
import calendar
import json
import logging
import math
import sqlite3
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from itertools import groupby
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from ml.paths import CLIMATE_DB, RAW

NASA = "https://power.larc.nasa.gov/api/temporal/monthly"
NASA_SOURCE = "NASA POWER / MERRA-2"
VARIABLES = ("T2M", "RH2M", "PRECTOTCORR")
CLIMATE_FIELDS = ("temperature", "humidity", "rainfall", "annual_rainfall")
NORMAL_YEARS = 15
MIN_YEARS = 10
FIRST_YEAR = 1982
SEASONS = {
    "Kharif": (6, 7, 8, 9, 10),
    "Rabi": (10, 11, 12, 1, 2, 3),
    "Zaid": (3, 4, 5, 6),
    "Whole Year": tuple(range(1, 13)),
}
logger = logging.getLogger(__name__)


def india_today():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def detected_season(month):
    if 6 <= month <= 10:
        return "Kharif"
    return "Rabi" if month >= 11 or month <= 2 else "Zaid"


def cell_for(latitude, longitude):
    return math.floor(latitude * 2 + 0.5), math.floor(longitude / 0.625 + 0.5)


def _request(mode, start, end, parameters, **coords):
    query = urlencode({
        **coords, "parameters": ",".join(parameters), "community": "AG",
        "start": start, "end": end, "format": "JSON",
    })
    request = Request(f"{NASA}/{mode}?{query}", headers={"User-Agent": "AgriSense/1.0"})
    for attempt in range(2):
        try:
            with urlopen(request, timeout=25) as response:
                return json.load(response)
        except HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == 1:
                raise
            wait = exc.headers.get("Retry-After", "2")
            time.sleep(min(30, int(wait)) if wait.isdigit() else 2)


def parse_series(parameters):
    rows = []
    for timestamp, temp in sorted(parameters["T2M"].items()):
        year, month = int(timestamp[:4]), int(timestamp[4:])
        if not 1 <= month <= 12:
            continue
        humidity = parameters["RH2M"].get(timestamp)
        rain = parameters["PRECTOTCORR"].get(timestamp)
        if temp is None or humidity is None or rain is None:
            continue
        if not (-70 <= temp <= 65 and 0 <= humidity <= 100 and 0 <= rain <= 200):
            continue
        days = calendar.monthrange(year, month)[1]
        rows.append((year, month, temp, humidity, round(rain * days, 3), days))
    return rows


def monthly_normals(series, year):
    # The same trailing-year rule is used when building features and serving.
    months = [[] for _ in range(12)]
    for y, month, temperature, humidity, rain, days in series:
        if year - NORMAL_YEARS <= y < year:
            months[month - 1].append((temperature, humidity, rain, days, y))
    normals = []
    for index, month in enumerate(months, 1):
        if len(month) < MIN_YEARS:
            continue
        days = sum(row[3] for row in month)
        normals.append({
            "month": index,
            "temperature": sum(row[0] * row[3] for row in month) / days,
            "humidity": sum(row[1] * row[3] for row in month) / days,
            "rainfall": sum(row[2] for row in month) / len(month),
            "days": days / len(month),
            "years": len(month),
            "first_year": month[0][4],
            "last_year": month[-1][4],
        })
    return normals


def seasonal_values(monthly, season):
    seasonal = [month for month in monthly if month["month"] in SEASONS[season]]
    values = dict.fromkeys(CLIMATE_FIELDS)
    if len(monthly) == 12:
        values["annual_rainfall"] = sum(month["rainfall"] for month in monthly)
    if len(seasonal) == len(SEASONS[season]):
        days = sum(month["days"] for month in seasonal)
        for field in ("temperature", "humidity"):
            values[field] = sum(month[field] * month["days"] for month in seasonal) / days
        values["rainfall"] = sum(month["rainfall"] for month in seasonal)
    return values


class PowerCache:
    def __init__(self, path=CLIMATE_DB):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.locks = [Lock() for _ in range(32)]
        with closing(self._connection()) as database, database:
            database.execute(
                "CREATE TABLE IF NOT EXISTS climate (lat INTEGER, lon INTEGER, "
                "start INTEGER NOT NULL, end INTEGER NOT NULL, series BLOB NOT NULL, PRIMARY KEY (lat, lon))"
            )

    def _connection(self):
        return sqlite3.connect(self.path, timeout=10)

    def read(self, cell):
        with closing(self._connection()) as database:
            record = database.execute(
                "SELECT start, end, series FROM climate WHERE lat = ? AND lon = ?", cell
            ).fetchone()
        if not record:
            return 0, 0, []
        return record[0], record[1], json.loads(zlib.decompress(record[2]))

    def put(self, values):
        packed = [
            (*cell, start, end, zlib.compress(json.dumps(rows, separators=(",", ":")).encode()))
            for cell, start, end, rows in values if rows
        ]
        with closing(self._connection()) as database, database:
            database.executemany(
                "INSERT INTO climate VALUES (?, ?, ?, ?, ?) ON CONFLICT(lat, lon) DO UPDATE "
                "SET start=excluded.start,end=excluded.end,series=excluded.series "
                "WHERE excluded.start <= climate.start AND excluded.end >= climate.end",
                packed,
            )

    def coverage(self):
        with closing(self._connection()) as database:
            return {
                (lat, lon): (start, end)
                for lat, lon, start, end in database.execute("SELECT lat, lon, start, end FROM climate")
            }

    def get(self, latitude, longitude, year, *, online=False):
        if latitude is None or longitude is None:
            return []
        cell = cell_for(latitude, longitude)
        start, end, existing = self.read(cell)
        if not online or (start <= year - NORMAL_YEARS and end >= year - 1):
            return existing
        with self.locks[hash(cell) % len(self.locks)]:
            start, end, existing = self.read(cell)
            if start <= year - NORMAL_YEARS and end >= year - 1:
                return existing
            try:
                first = min(start or FIRST_YEAR, year - NORMAL_YEARS)
                payload = _request(
                    "point", first, year - 1, VARIABLES, latitude=cell[0] / 2, longitude=cell[1] * 0.625,
                )
                series = parse_series(payload["properties"]["parameter"])
                self.put([(cell, first, year - 1, series)])
                return series or existing
            except (OSError, ValueError, KeyError, TypeError) as exc:
                logger.warning("NASA POWER unavailable for cell %s: %s", cell, exc)
                return existing


def _tile(cell):
    return cell[0] // 8, cell[1] // 6


def warm_cache(registry, cache, end):
    coverage = cache.coverage()
    wanted = {cell_for(d.latitude, d.longitude) for d in registry.districts.values() if d.has_coordinates}
    missing = sorted((cell for cell in wanted if coverage.get(cell, (9999, 0))[0] > FIRST_YEAR
                      or coverage.get(cell, (9999, 0))[1] < end), key=_tile)
    tiles = [(tile, set(group)) for tile, group in groupby(missing, key=_tile)]

    def fetch_tile(item):
        (lat, lon), cells = item
        bounds = {
            "latitude-min": lat * 4 - 0.01, "latitude-max": lat * 4 + 3.51,
            "longitude-min": lon * 3.75 - 0.01, "longitude-max": lon * 3.75 + 3.135,
        }
        try:
            points = {cell: {} for cell in cells}
            for variable in VARIABLES:
                response = _request("regional", FIRST_YEAR, end, (variable,), **bounds)
                for feature in response["features"]:
                    longitude, latitude = feature["geometry"]["coordinates"][:2]
                    cell = cell_for(latitude, longitude)
                    if cell in points:
                        points[cell].update(feature["properties"]["parameter"])
            results = [(cell, FIRST_YEAR, end, parse_series(raw)) for cell, raw in points.items()
                       if all(variable in raw for variable in VARIABLES)]
            cache.put(results)
            return sum(bool(rows) for _, _, _, rows in results)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning("NASA POWER tile %s unavailable: %s", item[0], exc)
            return 0

    print(f"NASA POWER: {len(wanted)} district grid cells, {len(missing)} to fetch across {len(tiles)} tiles.", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for index, count in enumerate(pool.map(fetch_tile, tiles), 1):
            print(f"Climate tile {index}/{len(tiles)}: {count} cells saved.", flush=True)
    remaining = wanted - cache.coverage().keys()
    if remaining:
        print(f"Trying the NASA point endpoint for {len(remaining)} remaining cells.", flush=True)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda cell: cache.get(cell[0] / 2, cell[1] * 0.625, end + 1, online=True), remaining))
    return len(wanted & cache.coverage().keys()), len(wanted)


def main():
    from ml.locations import read_boundaries

    parser = argparse.ArgumentParser(description="Preload district climatology for offline training and inference.")
    parser.add_argument("--end-year", type=int, default=india_today().year - 1)
    args = parser.parse_args()
    if not FIRST_YEAR <= args.end_year < india_today().year:
        parser.error("The end year must be a completed calendar year.")
    registry = read_boundaries(RAW / "in_district.shp")
    saved, total = warm_cache(registry, PowerCache(), args.end_year)
    print(f"Available climate grid cells: {saved}/{total}", flush=True)


if __name__ == "__main__":
    main()
