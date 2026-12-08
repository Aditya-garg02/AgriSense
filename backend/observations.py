"""Read-only dashboard summaries from AgriSense's published APY and district data."""

import json
import math
from collections import defaultdict
from functools import cached_property

import numpy as np
import pandas as pd
from shapely.geometry import mapping

from backend.companion import COMPANION
from ml.climate import cell_for, monthly_normals, seasonal_values
from ml.data import APY_KEY
from ml.inference import crop_summary
from ml.paths import PROCESSED

APY_SOURCE = "Directorate of Economics and Statistics / UPAg"
APY_LINK = "https://ckandev.indiadataportal.com/dataset/area-production-yield-apy"
BOUNDARY_LINK = "https://github.com/abhatia08/india_shp_2020"
SOIL_LINK = "https://doi.org/10.5281/zenodo.24269013"


class Observations:
    def __init__(self, engine, location=PROCESSED, companion=COMPANION):
        self.engine = engine
        self.location = location
        self.companion = companion

    @cached_property
    def apy(self):
        path = self.location / "apy.parquet"
        if not path.is_file():
            return pd.DataFrame(columns=["district", "crop", "season", "year", "area", "production"])
        return pd.read_parquet(path, columns=["district", "crop", "season", "year", "area", "production"])

    @cached_property
    def annual(self):
        frame = self.apy
        explicit_zero = [row for row in self.supplemental.get("reported_zero_production", []) if len(row) == 5]
        if explicit_zero:
            zero_production = pd.DataFrame(explicit_zero, columns=["district", "crop", "year", "season", "area"])
            present = pd.MultiIndex.from_frame(zero_production[APY_KEY]).isin(pd.MultiIndex.from_frame(frame[APY_KEY]))
            zero_production = zero_production.loc[~present]
            frame = pd.concat([frame, zero_production.assign(production=0.0)], ignore_index=True)
        keys = ["district", "crop", "year"]
        seasonal = frame[frame["season"].ne("Whole Year")]
        annual_only = frame[frame["season"].eq("Whole Year")]
        annual_only = annual_only.loc[
            ~pd.MultiIndex.from_frame(annual_only[keys]).isin(pd.MultiIndex.from_frame(seasonal[keys]))
        ]
        return pd.concat([seasonal, annual_only]).groupby(keys, as_index=False)[["area", "production"]].sum()

    @cached_property
    def supplemental(self):
        return json.loads(self.companion.read_text(encoding="utf-8")) if self.companion.is_file() else {}

    @cached_property
    def zeros(self):
        by_crop = defaultdict(set)
        for district, crop, year, season, *_ in self.supplemental.get("reported_zero_production", []):
            by_crop[(district, crop, season)].add(year)
        return by_crop

    @cached_property
    def geometry(self):
        features = []

        def round_coords(coordinates):
            if coordinates and isinstance(coordinates[0], (float, int)):
                return [round(value, 4) for value in coordinates]
            return [round_coords(part) for part in coordinates]

        for district in self.engine.registry.districts.values():
            if district.geometry is None:
                continue
            shape = district.geometry.simplify(0.017, preserve_topology=True)
            if shape.geom_type not in {"Polygon", "MultiPolygon"}:
                continue
            geometry = mapping(shape)
            geometry["coordinates"] = round_coords(geometry["coordinates"])
            features.append({"type": "Feature", "id": district.id, "geometry": geometry, "properties": {
                "state": district.state, "district": district.name, "id": district.id,
            }})
        return {"type": "FeatureCollection", "features": features, "source": BOUNDARY_LINK}

    @cached_property
    def geojson(self):
        return json.dumps(self.geometry, separators=(",", ":")).encode()

    def catalog(self):
        return {
            "years": sorted(map(int, self.apy["year"].unique())),
            "crops": sorted([crop_summary(crop) for crop in self.apy["crop"].unique()], key=lambda crop: crop["name"]),
            "districts": [{"id": district.id, "district": district.name, "state": district.state}
                          for district in self.engine.registry.districts.values() if district.geometry is not None],
            "latest_year": int(self.apy["year"].max()) if len(self.apy) else None,
        }

    def map_year(self, crop, year, level):
        data = self.annual
        selected = data.loc[data["crop"].eq(crop) & data["year"].eq(year)]
        records = {}
        states = defaultdict(lambda: [0.0, 0.0])
        for ident, area, production in selected[["district", "area", "production"]].itertuples(index=False, name=None):
            district = self.engine.registry.districts[ident]
            states[district.state][0] += area
            states[district.state][1] += production
            records[ident] = {"area_ha": area, "production_t": production, "yield_t_ha": production / area,
                              "name": district.name, "state": district.state}
        # Keep the scale constant across the crop's full history so colors
        # remain comparable as the year changes.
        history = data.loc[data["crop"].eq(crop)]
        scale = float((history["production"] / history["area"]).quantile(0.95)) if len(history) else None
        items = records if level == "district" else {
            state: {"area_ha": amounts[0], "production_t": amounts[1], "yield_t_ha": amounts[1] / amounts[0],
                    "name": state, "state": state} for state, amounts in states.items()
        }
        leaders = [{"id": ident, **item} for ident, item in
                   sorted(items.items(), key=lambda pair: (-pair[1]["yield_t_ha"], pair[0]))[:10]]
        return {"year": year, "crop": crop_summary(crop), "districts": records, "leaders": leaders,
                "scale": scale, "source": APY_SOURCE, "source_url": APY_LINK}

    def organic_carbon(self, district):
        carbon = self.supplemental.get("organic_carbon", {})
        return {"value": carbon.get(district.id), "estimated": False,
                "reference": district.name if district.id in carbon else None}

    def risk(self, district, crop, season, anomaly):
        frame = self.apy
        rows = frame.loc[frame["district"].eq(district.id) & frame["crop"].eq(crop) & frame["season"].eq(season)]
        reported = {int(row.year): row.production / row.area for row in rows.itertuples()}
        for year in self.zeros.get((district.id, crop, season), set()):
            reported.setdefault(year, 0.0)
        history = sorted(reported.items())[-15:]
        if len(history) < 5:
            return {"score": None, "observations": len(history), "reasons": ["insufficient_history"]}
        yields = np.asarray([value for _, value in history])
        mean = yields.mean()
        cv = float(yields.std(ddof=1) / mean) if mean > 0 else None
        median = float(np.median(yields))
        failure = [year for year, value in history if value == 0 or value < 0.4 * median]
        indicators = {"volatility_pct": 100 * cv if cv is not None else None,
                      "failure_years": failure, "rainfall_anomaly_pct": anomaly}
        reasons = []
        if cv is not None and cv >= 0.25:
            reasons.append("variable_yields")
        if failure:
            reasons.append("low_harvest_years")
        if anomaly is None or cv is None:
            return {"score": None, "observations": len(history), **indicators,
                    "reasons": [*reasons, "anomaly_unavailable" if anomaly is None else "insufficient_history"]}
        if abs(anomaly) >= 15:
            reasons.append("rainfall_deviation")
        score = (0.45 * min(cv / 0.60, 1) + 0.30 * min(abs(anomaly) / 40, 1)
                 + 0.25 * min(len(failure) / len(history) / 0.30, 1))
        return {"score": round(100 * score), "observations": len(history), **indicators,
                "reasons": reasons or ["steady_indicators"]}

    def peers(self, district, season, year):
        districts, features, sizes = self.peer_features(season, year)
        if district.id not in districts:
            return []
        index = districts.index(district.id)
        climate, soil, mix = ((features[:, section] - features[index, section]) ** 2 for section in sizes)
        shared = np.isfinite(soil).sum(axis=1)
        soil_distance = np.divide(np.nansum(soil, axis=1), shared, out=np.full(len(soil), np.inf), where=shared > 0)
        distance = np.sqrt((climate.mean(axis=1) + soil_distance + mix.sum(axis=1) / 2) / 3)
        order = np.argsort(distance)
        frame = self.apy
        result = []
        for position in [position for position in order if position != index and np.isfinite(distance[position])][:3]:
            ident = districts[position]
            peer = self.engine.registry.districts[ident]
            data = frame.loc[frame["district"].eq(ident) & frame["season"].eq(season)
                             & frame["year"].between(year - 11, year - 1)]
            performance = data.groupby("crop")[["area", "production"]].sum()
            counts = data.groupby("crop")["year"].nunique()
            performance = performance.loc[counts.ge(3)]
            # Compare each crop with its national median so sugarcane's
            # naturally higher tonnes per hectare cannot dominate every list.
            values = performance["production"] / performance["area"]
            ranking = values.div(self.crop_yield_medians).dropna().nlargest(3)
            result.append({
                "id": ident, "district": peer.name, "state": peer.state, "distance": float(distance[position]),
                "crops": [{"crop": crop_summary(crop), "yield_t_ha": float(values[crop]),
                           "vs_national": float(ratio)} for crop, ratio in ranking.items()],
            })
        return result

    @cached_property
    def crop_yield_medians(self):
        return (self.apy["production"] / self.apy["area"]).groupby(self.apy["crop"]).median()

    def peer_features(self, season, year):
        return self._peer_cache(season, year)

    @cached_property
    def _peer_cache(self):
        from functools import lru_cache

        @lru_cache(maxsize=12)
        def build(season, year):
            history = self.apy.loc[self.apy["year"].between(year - 11, year - 1) & self.apy["season"].eq(season)]
            mixes = history.pivot_table(index="district", columns="crop", values="area", aggfunc="sum", fill_value=0)
            mixes = mixes.div(mixes.sum(axis=1), axis=0)
            ids, values = [], []
            climate_by_cell = {}
            soil = self.engine.soils.snapshot(year)
            for ident, mix in mixes.iterrows():
                district = self.engine.registry.districts[ident]
                if not district.has_coordinates or ident not in soil:
                    continue
                cell = cell_for(district.latitude, district.longitude)
                if cell not in climate_by_cell:
                    normals = monthly_normals(self.engine.climate.read(cell)[2], year)
                    climate_by_cell[cell] = seasonal_values(normals, season)
                weather = climate_by_cell[cell]
                climate = [weather.get(name) for name in ("temperature", "humidity", "rainfall")]
                fields = [soil[ident].get(field, {}) for field in ("n", "p", "k", "ph")]
                measured = [row.get("value") if not row.get("estimated") else None for row in fields]
                if any(value is None or not math.isfinite(value) for value in climate) or all(value is None for value in measured):
                    continue
                ids.append(ident)
                values.append([*climate, *measured, *np.sqrt(mix.to_numpy())])
            matrix = np.asarray(values, dtype=float)
            if len(matrix):
                numeric = matrix[:, :7]
                observed_columns = np.isfinite(numeric).any(axis=0)
                actual = numeric[:, observed_columns]
                numeric[:, observed_columns] = (actual - np.nanmean(actual, axis=0)) / np.maximum(np.nanstd(actual, axis=0), 1e-6)
            return ids, matrix, (slice(0, 3), slice(3, 7), slice(7, None))

        return build
