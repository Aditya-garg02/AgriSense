"""Identical as-of feature definitions for training and serving."""

from functools import lru_cache

import numpy as np
import pandas as pd

from ml.climate import CLIMATE_FIELDS, cell_for, monthly_normals, seasonal_values
from ml.data import SOIL_FIELDS

CONTEXT_NUMERIC = [*CLIMATE_FIELDS, *SOIL_FIELDS, "irrigation"]
CONTEXT_CATEGORICAL = ["state", "season", "soil_type"]
YIELD_NUMERIC = ["year", "log_area", *CONTEXT_NUMERIC, "last_yield", "rolling_yield", "mean_yield", "median_yield"]
YIELD_CATEGORICAL = ["state", "district", "season", "crop", "soil_type"]
HISTORY_FIELDS = ["last_yield", "rolling_yield", "mean_yield", "median_yield"]
MISSING_CATEGORY = "Unreported"


def model_frame(frame, categorical, numeric):
    frame = frame.reindex(columns=[*categorical, *numeric]).copy()
    for column in categorical:
        frame[column] = frame[column].fillna(MISSING_CATEGORY).astype(str).astype(object)
    for column in numeric:
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype(float)
    return frame


def context_values(district, season, year, monthly, soils, irrigation):
    soil = soils.profile(district.id, year)
    return {
        "state": district.state, "season": season,
        **seasonal_values(monthly, season),
        **{field: item["value"] for field, item in soil.items()},
        "irrigation": irrigation.profile(district.id, season, year),
    }


def build_contexts(apy, registry, climate, soil, irrigation):
    periods = apy[["district", "year", "season"]].drop_duplicates()

    @lru_cache(maxsize=None)
    def climate_series(grid):
        return climate.read(grid)[2]

    rows = []
    for ident, records in periods.groupby("district"):
        district = registry.districts[ident]
        series = climate_series(cell_for(district.latitude, district.longitude)) if district.has_coordinates else []
        for year, group in records.groupby("year"):
            monthly = monthly_normals(series, year)
            for season in group["season"]:
                rows.append({"district": ident, "year": year,
                             **context_values(district, season, year, monthly, soil, irrigation)})
    return pd.DataFrame.from_records(rows)


def aggregate_years(apy, keys):
    result = apy.groupby([*keys, "year"], as_index=False)[["area", "production"]].sum()
    result["yield_t_ha"] = result["production"] / result["area"]
    return result


def history_features(prior, year):
    years, yields = prior
    if not len(years):
        return dict.fromkeys(HISTORY_FIELDS)
    last = yields[years == year - 1]
    rolling = yields[years >= year - 3]
    median = float(np.median(yields))
    return {
        "last_yield": float(last[0]) if len(last) else median,
        "rolling_yield": float(rolling.mean()) if len(rolling) else median,
        "mean_yield": float(yields.mean()),
        "median_yield": median,
    }


class HistoryBook:
    def __init__(self, apy):
        annual = aggregate_years(apy, ["district", "crop"])
        self.annual = {
            keys: (group["year"].to_numpy(), group["yield_t_ha"].to_numpy())
            for keys, group in annual.groupby(["district", "crop"])
        }
        by_season = aggregate_years(apy, ["district", "crop", "season"])
        self.by_season = {
            keys: group[["year", "yield_t_ha"]].to_records(index=False)
            for keys, group in by_season.groupby(["district", "crop", "season"])
        }
        self.last_year = int(apy["year"].max())
        self.first_year = int(apy["year"].min())

    def as_of(self, district, crop, year, cutoff=None):
        years, yields = self.annual.get((district, crop), (np.empty(0), np.empty(0)))
        valid = years < (year if cutoff is None else min(year, cutoff))
        return history_features((years[valid], yields[valid]), year)

    def trend(self, district, crop, season, year, *, cutoff=None):
        before = year if cutoff is None else min(year, cutoff)
        rows = [row for row in self.by_season.get((district, crop, season), ()) if row.year < before]
        if not rows:
            return []
        latest = rows[-1].year
        return [
            {"year": int(row.year), "yield_t_ha": float(row.yield_t_ha)}
            for row in rows if row.year >= latest - 9
        ]

    def supported(self, district, crop, season, year):
        rows = self.by_season.get((district, crop, season), ())
        return any(year - 12 <= row.year < year for row in rows)


def attach_history(frame, history, cutoffs=()):
    features = []
    index = frame[["district", "crop", "year"]].drop_duplicates()
    for district, crop, year in index.itertuples(index=False, name=None):
        latest = next((start for start, end in cutoffs if start <= year <= end), None)
        features.append({
            "district": district, "crop": crop, "year": year,
            **history.as_of(district, crop, year, latest),
        })
    frame = frame.merge(pd.DataFrame.from_records(features), on=["district", "crop", "year"], validate="many_to_one")
    return frame.assign(log_area=np.log1p(frame["area"]))
