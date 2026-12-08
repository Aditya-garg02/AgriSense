"""Published calendar windows, soil ratings and district fertilizer references."""

from ml.crops import CALENDAR_SOURCE, DES_CALENDAR, REGIONAL_SOWING, sowing_window

RATING_SOURCE = "https://rlbcau.ac.in/wp-content/uploads/2026/02/Agri-Life-11th-Issue-English.pdf#page=32"
FERTILIZER_SOURCE = "https://www.icar-ciah.org/include/pdf/advisory/2026/jun_2026/GFR_district_wise_03062026.pdf"
ROTATION_SOURCE = "https://www.icar-iipr.org.in/eco-efficient-farming/"
LEGUMES = {"gram", "lentil", "tur", "moong", "urad", "groundnut", "soybean", "guar"}
CEREALS = {"rice", "wheat", "maize", "barley", "bajra", "jowar", "ragi"}
NEXT_SEASON = {"Kharif": "Rabi", "Rabi": "Zaid", "Zaid": "Kharif"}

# Calendar months transcribed from DES Agricultural Statistics at a Glance,
# Appendix V. Missing crop/state pairs use an explicitly scoped ICAR window.
REGIONAL_HARVEST = {
    ("wheat", "Rabi"): {"Punjab": (3, 4), "Rajasthan": (3, 4), "Bihar": (3, 4), "Odisha": (4, 5)},
    ("rice", "Kharif"): {"Punjab": (10, 11), "Rajasthan": (10, 11), "Bihar": (9, 10), "Kerala": (9, 10),
                         "Andhra Pradesh": (11, 12), "Odisha": (9, 10), "Uttar Pradesh": (11, 12),
                         "Tamil Nadu": (6, 7), "Telangana": (11, 12)},
    ("rice", "Rabi"): {"Andhra Pradesh": (3, 4), "Bihar": (4, 5), "Kerala": (12, 1), "Odisha": (6, 7),
                      "Tamil Nadu": (5, 6), "Telangana": (6, 7)},
    ("rice", "Zaid"): {"Punjab": (5, 6), "Bihar": (7, 8)},
    ("gram", "Rabi"): {"Punjab": (3, 4), "Uttar Pradesh": (3, 4), "Andhra Pradesh": (2, 3), "Assam": (3, 4)},
    ("lentil", "Rabi"): {"Punjab": (3, 4), "Uttar Pradesh": (3, 4), "Andhra Pradesh": (3, 4)},
    ("maize", "Kharif"): {"Punjab": (9, 10), "Rajasthan": (10, 11), "Maharashtra": (10, 11),
                        "Uttar Pradesh": (9, 10), "Tamil Nadu": (10, 10)},
    ("maize", "Rabi"): {"Rajasthan": (3, 5), "Maharashtra": (3, 5), "Uttar Pradesh": (3, 5)},
    ("maize", "Zaid"): {"Rajasthan": (4, 5), "Uttar Pradesh": (5, 5), "Telangana": (5, 5)},
    ("cotton", "Kharif"): {"Punjab": (10, 11), "Rajasthan": (11, 12), "Maharashtra": (11, 1),
                         "Uttar Pradesh": (9, 11), "Tamil Nadu": (8, 9)},
    ("groundnut", "Kharif"): {"Andhra Pradesh": (10, 11), "Assam": (11, 12), "Odisha": (10, 11)},
    ("groundnut", "Rabi"): {"Andhra Pradesh": (3, 4), "Odisha": (3, 3)},
}
INDICATIVE = {
    "Kharif": ({"rice", "maize", "jowar", "bajra", "tur", "moong", "soybean", "cotton", "groundnut"}, (10, 11)),
    "Rabi": ({"wheat", "barley", "gram", "mustard", "lentil"}, (3, 4)),
}
BANDS = {
    "n": (280, 560, 840, "kg/ha"), "p": (10, 25, 50, "kg/ha"),
    "k": (120, 280, 525, "kg/ha"), "ph": (6.5, 7.5, 14, "pH"),
    "organic_carbon": (0.5, 0.75, 1.5, "%"),
}

# ICAR–IISS 2026 district tables. Values in kg/ha of N, P2O5 and K2O,
# with the crop and season matching the published table.
PUNJAB_DOSES = {
    "Amritsar": ((75, 30, 30), (100, 60, 35), (120, 50, 50)),
    "Bathinda": ((115, 30, 30), (60, 40, 35), (120, 50, 50)),
    "Faridkot": ((115, 30, 30), (75, 30, 35), (105, 50, 50)),
    "Fatehgarh Sahib": ((120, 30, 30), (75, 40, 40), (120, 50, 50)),
    "Fazilka": ((75, 30, 30), (80, 30, 35), (120, 50, 50)),
    "Gurdaspur": ((100, 30, 30), (50, 30, 30), (105, 50, 50)),
    "Hoshiarpur": ((110, 30, 30), (50, 30, 25), (120, 50, 50)),
    "Jalandhar": ((120, 30, 30), (55, 30, 35), (120, 50, 50)),
    "Kapurthala": ((120, 30, 30), (95, 30, 35), (65, 50, 35)),
    "Ludhiana": ((120, 30, 30), (95, 30, 35), (60, 50, 35)),
    "Malerkotla": ((120, 30, 30), (120, 35, 40), (120, 50, 50)),
}


def calendar_plan(crop, state, season, today):
    pairs = (crop, season)
    scope = "state_crop"
    source = DES_CALENDAR
    harvest = REGIONAL_HARVEST.get(pairs, {}).get(state) if state in REGIONAL_SOWING.get(pairs, {}) else None
    if harvest is None:
        eligible, harvest = INDICATIVE.get(season, (set(), None))
        if crop not in eligible:
            return {"stages": [], "today": today.isoformat(), "source_url": None, "scope": None}
        scope, source = "indicative_season", CALENDAR_SOURCE
        sow = (6, 7) if season == "Kharif" else (10, 12)
    else:
        window = sowing_window(crop, state, season)
        sow = window["start_month"], window["end_month"]
    grow_end = (harvest[0] - 2) % 12 + 1
    stages = [{"stage": "sowing", "start": sow[0], "end": sow[1]}]
    stages.append({"stage": "growing", "start": sow[1], "end": grow_end})
    stages.append({"stage": "harvest", "start": harvest[0], "end": harvest[1]})
    return {"stages": stages, "today": today.isoformat(), "source_url": source, "scope": scope}


def soil_report(observations, district, profile, crop):
    fields = {name: profile["conditions"][name] for name in ("n", "p", "k", "ph")}
    fields["organic_carbon"] = observations.organic_carbon(district)
    metrics = []
    for field, (low, high, maximum, unit) in BANDS.items():
        item = fields[field]
        if item.get("estimated"):
            item = {"value": None, "estimated": False, "reference": None, "method": "unavailable"}
        value = item["value"]
        band = ("low" if value < low else "high" if value > high else "medium") if value is not None else None
        metrics.append({**item, "field": field, "unit": unit, "low_threshold": low, "high_threshold": high,
                        "maximum": maximum, "band": band})
    order = [("rice", "Kharif"), ("wheat", "Rabi"), ("maize", "Kharif")]
    chosen = (crop, profile["season"])
    dose = None
    if district.state == "Punjab" and district.name in PUNJAB_DOSES and chosen in order:
        n, p, k = PUNJAB_DOSES[district.name][order.index(chosen)]
        dose = {"n": n, "p2o5": p, "k2o": k, "source_url": FERTILIZER_SOURCE + "#page=30"}
    return {"metrics": metrics, "fertilizer": dose, "rating_source_url": RATING_SOURCE}


def rotate(engine, district, profile, previous):
    matches, notice = engine.recommend(district, profile, limit=30)
    candidates = []
    for item in matches:
        crop = item["crop"]["id"]
        if crop == previous:
            continue
        if previous in CEREALS and crop in LEGUMES:
            multiplier, reason = 1.8, "pulse_after_cereal"
        elif previous in LEGUMES and crop in CEREALS:
            multiplier, reason = 1.4, "cereal_after_pulse"
        elif (previous in LEGUMES and crop in LEGUMES) or (previous in CEREALS and crop in CEREALS):
            multiplier, reason = 0.75, "district_fit"
        else:
            multiplier, reason = 1.0, "diversify_rotation"
        candidates.append({**item, "rotation_score": item["confidence_pct"] * multiplier, "reason": reason})
    return {"season": profile["season"], "recommendations": sorted(candidates, key=lambda row: -row["rotation_score"])[:3],
            "notice": notice, "source_url": ROTATION_SOURCE}
