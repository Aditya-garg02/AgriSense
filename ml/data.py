"""Normalize APY, Soil Health Card and irrigation observations."""

import json
import math
from collections import Counter
from functools import lru_cache

import numpy as np
import pandas as pd

from ml.crops import crop_id, read_priors
from ml.locations import District, Registry, code, key, read_boundaries, state_name
from ml.paths import PROCESSED, RAW

SOIL_SOURCE = "Soil Health Card (district survey medians)"
TEXTURE_SOURCE = "ISRIC SoilGrids 2.0 (district topsoil texture)"
IRRIGATION_SOURCE = "DES Land Use Statistics (historical share of crop area irrigated)"
SOIL_FIELDS = {"n": "N_kg_ha", "p": "P_kg_ha", "k": "K_kg_ha", "ph": "pH"}
SOIL_TEXTURES = ("Sandy", "Loamy", "Silty", "Clayey")
SEASON_NAMES = {"kharif": "Kharif", "rabi": "Rabi", "summer": "Zaid", "zaid": "Zaid", "wholeyear": "Whole Year"}
APY_KEY = ["district", "crop", "year", "season"]


def start_year(values):
    return pd.to_numeric(values.astype(str).str.extract(r"^\s*(\d{4})")[0], errors="coerce").astype("Int64")


def match_locations(frame, registry, *, state="state_name", name="district_name", district_code="district_code"):
    columns = [state, name, district_code]
    unique = frame[columns].drop_duplicates()
    matches = [registry.match(s, d, lgd, fuzzy=True) for s, d, lgd in unique.itertuples(index=False, name=None)]
    unique = unique.assign(district=[m[0] for m in matches], match_method=[m[1] for m in matches])
    return frame.merge(unique, on=columns, how="left", validate="many_to_one"), unique


def extend_registry(registry, tables):
    districts = list(registry.districts.values())
    seen_codes = set(registry.lgd)
    seen_names = set(registry.names)
    for frame in tables:
        for state, district, raw_code in frame[["state_name", "district_name", "district_code"]].drop_duplicates().itertuples(index=False, name=None):
            if pd.isna(state) or pd.isna(district):
                continue
            ident = code(raw_code)
            state = state_name(state)
            name = str(district).strip().title()
            pair = key(state), key(name)
            matched, method = registry.match(state, name, ident)
            if not ident or matched or method == "ambiguous" or ident in seen_codes or pair in seen_names:
                continue
            # LGD-coded districts from newer releases can have APY history
            # before their geometry is included in our boundary snapshot.
            districts.append(District(f"lgd-{ident}", state, name, lgd=ident))
            seen_codes.add(ident)
            seen_names.add(pair)
    return Registry(districts)


def clean_apy(frame, registry, source):
    stats = {"raw": int(len(frame))}
    frame = frame.copy()
    frame["crop"] = frame["crop_name"].map(crop_id)
    frame["season"] = frame["season"].map(key).map(SEASON_NAMES)
    frame["year"] = start_year(frame["year"])
    valid = frame["crop"].notna() & frame["season"].notna() & frame["year"].between(1997, 2100)
    stats["unsupported_crop_season_or_year"] = int((~valid.fillna(False)).sum())
    frame = frame.loc[valid].copy()
    if source == "DES":
        valid_units = frame["area_unit"].eq("Hectare") & frame["production_unit"].eq("Tonnes")
        stats["unrecognized_units"] = int((~valid_units).sum())
        frame = frame.loc[valid_units].copy()
    frame, matches = match_locations(frame, registry)
    stats["unmatched_district"] = int(frame["district"].isna().sum())
    frame = frame.dropna(subset=["district"])
    area = pd.to_numeric(frame["area"], errors="coerce").replace([np.inf, -np.inf], np.nan)
    production = pd.to_numeric(frame["production"], errors="coerce").replace([np.inf, -np.inf], np.nan)
    reported = pd.to_numeric(frame["yield"], errors="coerce").replace([np.inf, -np.inf], np.nan)
    if source == "DES":
        factor = frame["crop"].map({"cotton": 0.17, "jute": 0.18, "mesta": 0.18}).fillna(1.0)
        production = production * factor
        reported = reported * factor
    else:
        reported = reported / 1000  # UPAg publishes crop yields in kg/ha.
    reconstructed = production.isna() & area.gt(0) & reported.gt(0)
    stats["production_recovered_from_reported_yield"] = int(reconstructed.sum())
    production = production.where(~reconstructed, reported * area)
    valid = area.gt(0) & production.gt(0)
    stats["nonpositive_or_missing_area_or_production"] = int((~valid).sum())
    frame = frame.loc[valid, APY_KEY].assign(area=area[valid], production=production[valid])
    frame["yield_t_ha"] = frame["production"] / frame["area"]
    if source == "UPAg":
        expected = reported.loc[valid]
        consistent = expected.isna() | (frame["yield_t_ha"] - expected).abs().le(np.maximum(0.05, expected * 0.15))
        stats["unit_consistency_failures"] = int((~consistent).sum())
        frame = frame.loc[consistent]
    frame = frame.drop_duplicates()
    repeated = frame.duplicated(subset=APY_KEY, keep=False)
    stats["conflicting_key_rows"] = int(repeated.sum())
    frame = frame.loc[~repeated].assign(source=source)
    stats["usable_before_source_merge"] = int(len(frame))
    return frame, stats, matches.assign(source=source)


def log_iqr_limits(frame):
    logged = np.log(frame["yield_t_ha"])
    quartiles = logged.groupby(frame["crop"]).quantile([0.25, 0.75]).unstack()
    span = (quartiles[0.75] - quartiles[0.25]).clip(lower=0.12)
    return pd.DataFrame({"low": np.exp(quartiles[0.25] - 3 * span), "high": np.exp(quartiles[0.75] + 3 * span)})


def plausible_rows(frame, limits):
    lower = frame["crop"].map(limits["low"])
    upper = frame["crop"].map(limits["high"])
    return frame["yield_t_ha"].between(lower, upper) | lower.isna()


def read_soil(path, registry, *, all_cycles=False):
    frame = pd.read_csv(path)
    frame, matches = match_locations(frame, registry, district_code="dist_code")
    fields = {}
    for field, label in SOIL_FIELDS.items():
        values = frame[f"{label}_median"]
        quality = frame[f"{label}_n"].ge(10) & frame["pct_flag_range"].le(10)
        if field == "n":
            quality &= frame["pct_N_zero"].le(50)
        maximum = {"n": 2000, "p": 1000, "k": 3000, "ph": 14}[field]
        fields[field] = values.where(quality & values.gt(0) & values.le(maximum))
    result = frame[["district", "n_samples"]].assign(**fields).dropna(subset=["district"])
    if not all_cycles:
        years = frame["cycle"].str.extract(r"^(\d{4})-(\d{2})$")
        available = pd.to_numeric(years[0], errors="coerce") // 100 * 100 + pd.to_numeric(years[1], errors="coerce") + 1
        result["available"] = available
        result = result.dropna(subset=["available"])
    return result, matches.assign(source="SHC all cycles" if all_cycles else "SHC survey cycles")


def read_texture(path, registry):
    frame = pd.read_csv(path).rename(columns={"stname": "state_name", "dtname": "district_name", "Dist_LGD": "district_code"})
    frame, _ = match_locations(frame, registry)
    frame = frame.dropna(subset=["district"])
    values = {}
    for district, clay, sand, silt, replaced in frame[
        ["district", "soil_clay_pct_0_30cm", "soil_sand_pct_0_30cm", "soil_silt_pct_0_30cm", "soil_filled_from_nearest"]
    ].itertuples(index=False, name=None):
        if pd.isna(clay) or pd.isna(sand) or pd.isna(silt):
            continue
        # Broad texture classes for the interface, using the published shares.
        texture = "Clayey" if clay >= 35 else "Sandy" if sand >= 55 else "Silty" if silt >= 55 else "Loamy"
        values[district] = {"value": texture, "estimated": True, "source": TEXTURE_SOURCE,
                            "method": "nearby_pixel" if pd.notna(replaced) else "district_mapped"}
    return values


def distance_km(a, b):
    angle = math.radians
    phi_a, phi_b = angle(a.latitude), angle(b.latitude)
    delta = math.sin((phi_b - phi_a) / 2) ** 2 + math.cos(phi_a) * math.cos(phi_b) * math.sin(
        angle(b.longitude - a.longitude) / 2
    ) ** 2
    return 12742 * math.asin(min(1, math.sqrt(delta)))


class SoilBook:
    def __init__(self, cycles, all_cycles, textures, registry):
        self.cycles = cycles
        self.all_cycles = all_cycles
        self.textures = textures
        self.registry = registry

    def districts_for_year(self, year):
        if not self.cycles.empty and year >= self.cycles["available"].max():
            available = self.all_cycles.sort_values("n_samples")
        else:
            available = self.cycles[self.cycles["available"].le(year)].sort_values(["available", "n_samples"])
        return available.groupby("district", sort=False)[list(SOIL_FIELDS)].last().dropna(how="all")

    @lru_cache(maxsize=64)
    def snapshot(self, year):
        observed = self.districts_for_year(year)
        observed["state"] = observed.index.map(lambda ident: self.registry.districts[ident].state)
        states = {state: group.drop(columns="state") for state, group in observed.groupby("state")}
        answers = {}
        for district in self.registry.districts.values():
            state = states.get(district.state)
            if state is None:
                continue
            direct = state.loc[district.id].dropna().to_dict() if district.id in state.index else {}
            result = {field: {"value": value, "source": SOIL_SOURCE, "method": "district", "estimated": False}
                      for field, value in direct.items()}
            missing = set(SOIL_FIELDS) - result.keys()
            if missing:
                means = state.mean().dropna().to_dict()
                nearby = []
                if district.has_coordinates:
                    nearby = sorted(
                        (distance_km(district, candidate), ident)
                        for ident in state.index if ident != district.id
                        and (candidate := self.registry.districts[ident]).has_coordinates
                    )
                for field in missing:
                    candidate = next((ident for distance, ident in nearby
                                      if distance <= 120 and pd.notna(state.at[ident, field])), None)
                    if candidate:
                        result[field] = {"value": float(state.at[candidate, field]), "source": SOIL_SOURCE,
                                         "method": "nearby", "estimated": True,
                                         "reference": self.registry.districts[candidate].name}
                    elif field in means:
                        result[field] = {"value": means[field], "source": SOIL_SOURCE, "method": "state_average",
                                         "estimated": True, "reference": district.state}
            answers[district.id] = result
        return answers

    def profile(self, district, year):
        values = dict(self.snapshot(year).get(district, {}))
        if district in self.textures:
            values["soil_type"] = self.textures[district]
        return values


def read_irrigation(path, registry, apy):
    columns = ["state_name", "district_name", "district_code", "crop_name", "year", "season", "area"]
    frame = pd.read_csv(path, usecols=columns, low_memory=False)
    frame = frame.rename(columns={"area": "irrigated_ha"})
    frame["irrigated_ha"] = pd.to_numeric(frame["irrigated_ha"], errors="coerce")
    frame["crop"] = frame["crop_name"].map(crop_id)
    frame["year"] = start_year(frame["year"])
    frame["season"] = frame["season"].map(key).map(SEASON_NAMES)
    frame = frame[frame["irrigated_ha"].ge(0)].dropna(subset=["crop", "year", "season"])
    frame, _ = match_locations(frame, registry)
    frame = frame[APY_KEY + ["irrigated_ha"]].dropna(subset=["district"]).drop_duplicates()
    frame = frame.loc[~frame.duplicated(subset=APY_KEY, keep=False)]
    matched = apy[APY_KEY + ["area"]].merge(frame, on=APY_KEY, validate="one_to_one")
    matched = matched[matched["irrigated_ha"].le(matched["area"] * 1.05)].copy()
    matched["irrigated_ha"] = matched[["area", "irrigated_ha"]].min(axis=1)
    return matched.groupby(["district", "season", "year"], as_index=False)[["irrigated_ha", "area"]].sum()


class IrrigationBook:
    def __init__(self, observations):
        self.observations = observations

    @lru_cache(maxsize=64)
    def snapshot(self, year):
        observed = self.observations
        recent = observed[observed["year"].between(year - 6, year - 1)]
        sums = recent.groupby(["district", "season"])[["irrigated_ha", "area"]].sum()
        return sums["irrigated_ha"].div(sums["area"]).to_dict()

    def profile(self, district, season, year):
        return self.snapshot(year).get((district, season))


def prepare_data(raw=RAW, processed=PROCESSED):
    des = pd.read_csv(raw / "apy.csv", low_memory=False)
    upag = pd.read_csv(raw / "apy_upag.csv", low_memory=False)
    registry = extend_registry(read_boundaries(raw / "in_district.shp"), (des, upag))
    original, des_stats, des_matches = clean_apy(des, registry, "DES")
    recent, upag_stats, upag_matches = clean_apy(upag, registry, "UPAg")
    # Prefer the DES series while it is available. The verified UPAg extract
    # extends the end of the series and fills missing DES crop records.
    apy = pd.concat([original, recent], ignore_index=True).drop_duplicates(subset=APY_KEY, keep="first")
    apy["year"] = apy["year"].astype(int)
    apy = apy.sort_values(APY_KEY).reset_index(drop=True)
    cycles, cycle_matches = read_soil(raw / "shc_district_cycles.csv", registry)
    all_cycles, soil_matches = read_soil(raw / "shc_district_all.csv", registry, all_cycles=True)
    texture = read_texture(raw / "soil_texture.csv", registry)
    soils = SoilBook(cycles, all_cycles, texture, registry)
    irrigation = IrrigationBook(read_irrigation(raw / "irrigated_area.csv", registry, apy))
    priors = read_priors(raw / "ecocrop.parquet")
    processed.mkdir(parents=True, exist_ok=True)
    apy.to_parquet(processed / "apy.parquet", index=False)
    pd.concat([des_matches, upag_matches, cycle_matches, soil_matches], ignore_index=True).to_csv(
        processed / "district_alias_matches.csv", index=False,
    )
    stats = {
        "APY": {"DES": des_stats, "UPAg": upag_stats, "merged_rows": int(len(apy)),
                "merged_sources": dict(Counter(apy["source"])), "first_year": int(apy["year"].min()),
                "last_year": int(apy["year"].max()), "crop_count": int(apy["crop"].nunique()),
                "districts_with_apy": int(apy["district"].nunique())},
        "locations": {"districts": len(registry.districts),
                      "with_centroid": sum(d.has_coordinates for d in registry.districts.values())},
        "soil": {"cycle_rows": len(cycles), "districts": int(all_cycles["district"].nunique()),
                 "districts_with_texture": len(texture)},
        "irrigation": {"district_season_year_rows": len(irrigation.observations)},
        "ecocrop": {"mapped_crops": len(priors)},
    }
    (processed / "coverage.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return apy, registry, soils, irrigation, priors, stats
