"""Extract dashboard-only observations from the existing source and model files."""

import json

import joblib
import pandas as pd

from ml.crops import crop_id
from ml.data import APY_KEY, SEASON_NAMES, match_locations, start_year
from ml.locations import key
from ml.paths import BUNDLE, PROCESSED, RAW

COMPANION = PROCESSED / "dashboard_observations.json"


def extract(registry, observations, raw=RAW):
    positive_keys = pd.MultiIndex.from_frame(observations[APY_KEY])
    reported_zero = {}
    for filename in ("apy.csv", "apy_upag.csv"):
        columns = [
            "state_name", "district_name", "district_code", "crop_name", "year", "season",
            "area", "production", "yield",
        ]
        if filename == "apy.csv":
            columns.extend(["area_unit", "production_unit"])
        frame = pd.read_csv(raw / filename, usecols=columns, low_memory=False)
        if filename == "apy.csv":
            frame = frame.loc[frame["area_unit"].eq("Hectare") & frame["production_unit"].eq("Tonnes")]
        positive_area = frame["area"].between(0, float("inf"), inclusive="neither")
        frame = frame.loc[positive_area & frame["production"].eq(0) & frame["yield"].eq(0)].copy()
        frame["crop"] = frame["crop_name"].map(crop_id)
        frame["season"] = frame["season"].map(key).map(SEASON_NAMES)
        frame["year"] = start_year(frame["year"])
        frame, _ = match_locations(frame, registry)
        frame = frame.loc[frame["year"].between(1997, 2100)].dropna(subset=APY_KEY)
        frame = frame.loc[~pd.MultiIndex.from_frame(frame[APY_KEY]).isin(positive_keys)]
        unique = frame[APY_KEY + ["area"]].drop_duplicates()
        unique = unique.loc[~unique.duplicated(subset=APY_KEY, keep=False)]
        for district, crop, year, season, area in unique.itertuples(index=False, name=None):
            reported_zero.setdefault((district, crop, int(year), season), float(area))

    soil = pd.read_csv(raw / "shc_district_all.csv")
    soil, _ = match_locations(soil, registry, district_code="dist_code")
    valid = soil["OC_pct_n"].ge(10) & soil["pct_flag_range"].le(10) & soil["OC_pct_median"].between(0, 20)
    carbon = soil.loc[valid].dropna(subset=["district"]).sort_values("OC_pct_n").drop_duplicates("district", keep="last")
    return {
        "reported_zero_production": [(*ident, reported_zero[ident]) for ident in sorted(reported_zero)],
        "organic_carbon": carbon.set_index("district")["OC_pct_median"].to_dict(),
    }


if __name__ == "__main__":
    registry = joblib.load(BUNDLE)["registry"]
    data = extract(registry, pd.read_parquet(PROCESSED / "apy.parquet"))
    COMPANION.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(f"{len(data['reported_zero_production'])} reported zero-production observations, "
          f"{len(data['organic_carbon'])} district organic-carbon medians.")
