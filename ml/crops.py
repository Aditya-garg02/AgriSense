"""Crop identity, ecological priors, and season-specific price references."""

from dataclasses import dataclass

import pandas as pd

from ml.locations import key

CALENDAR_SOURCE = "https://icar.org.in/sites/default/files/Circulars/India_BRICS_Agriculture_Report.pdf#page=6"
DES_CALENDAR = "https://nccd.gov.in/uploads/Agricultural_Statisitcs_at_a_Glance_2024_25_11da3cd37d.pdf#page=443"
PRICE_SOURCE = "https://desagri.gov.in/wp-content/uploads/2026/11/MSP-Statement_English.pdf"
ECOCROP_SOURCE = "https://cgiar-climate-data-hub.github.io/catalog/ecocrop/"


@dataclass(frozen=True)
class Crop:
    name: str
    hindi: str
    species: str
    icon: str = "🌱"


CROPS = {
    "rice": Crop("Rice", "धान", "Oryza sativa", "🌾"),
    "wheat": Crop("Wheat", "गेहूँ", "Triticum aestivum", "🌾"),
    "maize": Crop("Maize", "मक्का", "Zea mays", "🌽"),
    "gram": Crop("Chickpea", "चना", "Cicer arietinum", "🫘"),
    "mustard": Crop("Rapeseed & mustard", "सरसों", "Brassica juncea", "🌼"),
    "barley": Crop("Barley", "जौ", "Hordeum vulgare", "🌾"),
    "lentil": Crop("Lentil", "मसूर", "Lens culinaris", "🫘"),
    "tur": Crop("Pigeon pea", "अरहर", "Cajanus cajan", "🫘"),
    "moong": Crop("Mung bean", "मूँग", "Vigna radiata", "🫘"),
    "urad": Crop("Black gram", "उड़द", "Vigna mungo", "🫘"),
    "groundnut": Crop("Groundnut", "मूँगफली", "Arachis hypogaea", "🥜"),
    "bajra": Crop("Pearl millet", "बाजरा", "Pennisetum glaucum", "🌾"),
    "jowar": Crop("Sorghum", "ज्वार", "Sorghum bicolor", "🌾"),
    "ragi": Crop("Finger millet", "रागी", "Eleusine coracana ssp. coracana", "🌾"),
    "soybean": Crop("Soybean", "सोयाबीन", "Glycine max", "🫘"),
    "cotton": Crop("Cotton lint", "कपास का रेशा", "Gossypium hirsutum", "🌿"),
    "sugarcane": Crop("Sugarcane", "गन्ना", "Saccharum officinarum"),
    "jute": Crop("Jute", "जूट", "Corchorus capsularis"),
    "mesta": Crop("Mesta", "मेस्टा", "Hibiscus cannabinus"),
    "sesamum": Crop("Sesame", "तिल", "Sesamum indicum"),
    "sunflower": Crop("Sunflower", "सूरजमुखी", "Helianthus annuus", "🌻"),
    "linseed": Crop("Linseed", "अलसी", "Linum usitatissimum"),
    "safflower": Crop("Safflower", "कुसुम", "Carthamus tinctorius", "🌼"),
    "castor": Crop("Castor seed", "अरंडी", "Ricinus communis"),
    "guar": Crop("Guar seed", "ग्वार", "Cyamopsis tetragonoloba"),
    "niger": Crop("Niger seed", "रामतिल", "Guizotia abyssinica"),
    "potato": Crop("Potato", "आलू", "Solanum tuberosum", "🥔"),
    "onion": Crop("Onion", "प्याज़", "Allium cepa", "🧅"),
    "watermelon": Crop("Watermelon", "तरबूज", "Citrullus lanatus", "🍉"),
}
_CROP_NAMES = {key(item.name): ident for ident, item in CROPS.items()} | {
    "arhartur": "tur", "arhar": "tur", "paddy": "rice", "bajra": "bajra",
    "masoor": "lentil", "masur": "lentil", "urad": "urad",
    "moonggreengram": "moong", "jowar": "jowar", "ragi": "ragi",
    "soyabean": "soybean", "sesamum": "sesamum", "cotton": "cotton",
    "rapeseedmustard": "mustard",
}

# Rupees per quintal of the same commodity form as the forecast. The cotton
# MSP applies to seed cotton, so it cannot be applied to tonnes of lint.
MSP = {
    "Kharif": {
        "rice": 2441, "jowar": 4023, "bajra": 2900, "ragi": 5205, "maize": 2410,
        "tur": 8450, "moong": 8780, "urad": 8200, "groundnut": 7517,
        "sunflower": 8343, "soybean": 5708, "sesamum": 10346, "niger": 10052, "jute": 5925,
    },
    "Rabi": {"wheat": 2610, "barley": 2286, "gram": 5958, "lentil": 7390, "mustard": 6613, "safflower": 7215},
}
MONTHS = {"Kharif": (6, 7), "Rabi": (10, 12), "Zaid": (3, 4)}
REGIONAL_SOWING = {
    ("rice", "Kharif"): {"Andhra Pradesh": (5, 6), "Bihar": (6, 7), "Kerala": (4, 5), "Odisha": (5, 6),
                         "Punjab": (5, 7), "Rajasthan": (6, 7), "Tamil Nadu": (3, 4),
                         "Telangana": (6, 7), "Uttar Pradesh": (6, 7), "Uttarakhand": (5, 6)},
    ("rice", "Rabi"): {"Andhra Pradesh": (11, 12), "Bihar": (10, 11), "Kerala": (9, 10),
                      "Odisha": (12, 1), "Tamil Nadu": (1, 2), "Telangana": (11, 12), "Uttar Pradesh": (9, 11)},
    ("rice", "Zaid"): {"Andhra Pradesh": (3, 4), "Bihar": (2, 3), "Kerala": (12, 1),
                      "Odisha": (4, 5), "Telangana": (3, 4), "Uttar Pradesh": (4, 5)},
    ("wheat", "Rabi"): {"Bihar": (11, 12), "Punjab": (10, 12), "Rajasthan": (11, 1), "Odisha": (11, 12)},
    ("gram", "Rabi"): {"Punjab": (10, 11), "Uttar Pradesh": (10, 11), "Andhra Pradesh": (10, 11), "Assam": (10, 11)},
    ("lentil", "Rabi"): {"Punjab": (10, 11), "Uttar Pradesh": (10, 11), "Andhra Pradesh": (10, 11), "Assam": (10, 11)},
    ("cotton", "Kharif"): {"Punjab": (4, 5), "Rajasthan": (4, 5), "Maharashtra": (6, 6),
                         "Uttar Pradesh": (4, 6), "Tamil Nadu": (6, 8)},
    ("maize", "Kharif"): {"Punjab": (5, 6), "Rajasthan": (6, 7), "Maharashtra": (7, 8),
                        "Uttar Pradesh": (6, 7), "Tamil Nadu": (6, 7), "Telangana": (6, 7)},
    ("maize", "Rabi"): {"Rajasthan": (10, 12), "Maharashtra": (10, 12), "Uttar Pradesh": (10, 11),
                      "Tamil Nadu": (9, 10), "Telangana": (10, 1)},
    ("maize", "Zaid"): {"Rajasthan": (2, 3), "Uttar Pradesh": (2, 3), "Tamil Nadu": (5, 5), "Telangana": (1, 3)},
    ("groundnut", "Kharif"): {"Andhra Pradesh": (6, 8), "Assam": (7, 8), "Odisha": (6, 7), "Punjab": (5, 6)},
    ("groundnut", "Rabi"): {"Andhra Pradesh": (11, 12), "Odisha": (11, 1)},
}


def crop_id(value):
    normalized = key(value)
    return normalized if normalized in CROPS else _CROP_NAMES.get(normalized)


def sowing_window(crop, state, season):
    region = REGIONAL_SOWING.get((crop, season), {}).get(state)
    start, end = region or MONTHS[season]
    return {"start_month": start, "end_month": end, "source": DES_CALENDAR if region else CALENDAR_SOURCE,
            "scope": "state_crop" if region else "indicative_season"}


def price_for(crop, season, year):
    price = MSP.get(season, {}).get(crop)
    if price is None or year != 2026:
        return None
    cycle = "2027–28" if season == "Rabi" else "2026–27"
    return {"inr_per_quintal": price, "marketing_season": cycle, "source": PRICE_SOURCE}


ECO_FIELDS = {
    "temperature": ("tmin", "topmn", "topmx", "tmax"),
    "annual_rainfall": ("rmin", "ropmn", "ropmx", "rmax"),
    "ph": ("phmin", "phopmn", "phopmx", "phmax"),
}


def read_priors(path):
    data = pd.read_parquet(path)
    names = data["scientificname"].astype(str).str.casefold().str.strip()
    priors = {}
    for ident, crop in CROPS.items():
        matches = data[names.eq(crop.species.casefold())]
        if matches.empty:
            continue
        row = matches.iloc[0]
        bounds = {}
        for field, labels in ECO_FIELDS.items():
            values = [pd.to_numeric(row[label], errors="coerce") for label in labels]
            if all(pd.notna(values)) and values == sorted(values) and values[0] < values[-1]:
                bounds[field] = tuple(map(float, values))
        if bounds:
            priors[ident] = bounds
    return priors


def suitability(prior, values, irrigated=False):
    """Compare annual precipitation, seasonal temperature and pH to EcoCrop."""
    factor = 1.0
    reasons = []
    for field, (lower, ideal_low, ideal_high, upper) in prior.items():
        value = values.get(field)
        if value is None or pd.isna(value):
            continue
        if ideal_low <= value <= ideal_high:
            score, status = 1.0, "optimal"
        elif value < lower or value > upper:
            score, status = 0.0, "outside"
        elif value < ideal_low:
            score, status = max(0.05, (value - lower) / (ideal_low - lower)), "tolerated"
        else:
            score, status = max(0.05, (upper - value) / (upper - ideal_high)), "tolerated"
        if field == "annual_rainfall" and irrigated and value < ideal_low:
            score, status = max(score, 0.8), "irrigation"
        # Crops are grown beyond optimum conditions, so temper the soft
        # penalties. An absolute mismatch still excludes the candidate.
        factor *= score ** 0.45
        reasons.append({
            "field": field, "value": float(value), "status": status,
            "optimal_min": ideal_low, "optimal_max": ideal_high, "absolute_min": lower, "absolute_max": upper,
        })
    return factor, reasons
