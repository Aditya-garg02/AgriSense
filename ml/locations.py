"""Canonical district identifiers and conservative cross-source name matching."""

import re
import unicodedata
from dataclasses import dataclass, replace
from difflib import SequenceMatcher
from functools import cached_property
from pathlib import Path

import shapefile
from shapely import Point, STRtree, make_valid
from shapely.geometry import shape


def key(value):
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value).casefold()).replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "", text)


STATE_ALIASES = {
    "andamanandnicobarisland": "Andaman and Nicobar Islands",
    "andamanandnicobar": "Andaman and Nicobar Islands",
    "andamannicobarislands": "Andaman and Nicobar Islands",
    "jammuandkashmir": "Jammu and Kashmir",
    "chattisgarh": "Chhattisgarh",
    "chhatishgarh": "Chhattisgarh",
    "orissa": "Odisha",
    "uttaranchal": "Uttarakhand",
    "pondicherry": "Puducherry",
    "telengana": "Telangana",
    "nctofdelhi": "Delhi",
    "dadraandnagarhaveli": "Dadra and Nagar Haveli and Daman and Diu",
    "damananddiu": "Dadra and Nagar Haveli and Daman and Diu",
    "dnhdd": "Dadra and Nagar Haveli and Daman and Diu",
}

# True renames or common alternate spellings. Parent-district totals are never
# distributed across newly carved districts.
DISTRICT_ALIASES = {
    ("Haryana", "Gurgaon"): ("Haryana", "Gurugram"),
    ("Haryana", "Mewat"): ("Haryana", "Nuh"),
    ("Haryana", "Mohindergarh"): ("Haryana", "Mahendragarh"),
    ("Uttar Pradesh", "Allahabad"): ("Uttar Pradesh", "Prayagraj"),
    ("Uttar Pradesh", "Faizabad"): ("Uttar Pradesh", "Ayodhya"),
    ("Uttar Pradesh", "Jyotiba Phule Nagar"): ("Uttar Pradesh", "Amroha"),
    ("Uttar Pradesh", "Sant Ravidas Nagar"): ("Uttar Pradesh", "Bhadohi"),
    ("Uttar Pradesh", "Kanshiram Nagar"): ("Uttar Pradesh", "Kasganj"),
    ("Uttar Pradesh", "Mahamaya Nagar"): ("Uttar Pradesh", "Hathras"),
    ("Odisha", "Baleshwar"): ("Odisha", "Balasore"),
    ("Odisha", "Kendujhar"): ("Odisha", "Keonjhar"),
    ("Madhya Pradesh", "Hoshangabad"): ("Madhya Pradesh", "Narmadapuram"),
    ("Maharashtra", "Aurangabad"): ("Maharashtra", "Chhatrapati Sambhajinagar"),
    ("Maharashtra", "Osmanabad"): ("Maharashtra", "Dharashiv"),
    ("Maharashtra", "Ahmednagar"): ("Maharashtra", "Ahilyanagar"),
    ("Karnataka", "Belgaum"): ("Karnataka", "Belagavi"),
    ("Karnataka", "Bijapur"): ("Karnataka", "Vijayapura"),
    ("Karnataka", "Bellary"): ("Karnataka", "Ballari"),
    ("Karnataka", "Gulbarga"): ("Karnataka", "Kalaburagi"),
    ("Karnataka", "Mysore"): ("Karnataka", "Mysuru"),
    ("Karnataka", "Shimoga"): ("Karnataka", "Shivamogga"),
    ("Karnataka", "Tumkur"): ("Karnataka", "Tumakuru"),
    ("Karnataka", "Bangalore Rural"): ("Karnataka", "Bengaluru Rural"),
    ("Karnataka", "Bangalore Urban"): ("Karnataka", "Bengaluru Urban"),
    ("Karnataka", "Bangalore"): ("Karnataka", "Bengaluru Urban"),
    ("Kerala", "Alleppey"): ("Kerala", "Alappuzha"),
    ("Kerala", "Trivandrum"): ("Kerala", "Thiruvananthapuram"),
    ("Kerala", "Calicut"): ("Kerala", "Kozhikode"),
    ("Kerala", "Palghat"): ("Kerala", "Palakkad"),
    ("Punjab", "Muktsar"): ("Punjab", "Sri Muktsar Sahib"),
    ("Punjab", "Mohali"): ("Punjab", "SAS Nagar"),
    ("Punjab", "Sahibzada Ajit Singh Nagar"): ("Punjab", "SAS Nagar"),
    ("Punjab", "Nawanshahr"): ("Punjab", "Shaheed Bhagat Singh Nagar"),
    ("Uttarakhand", "Hardwar"): ("Uttarakhand", "Haridwar"),
    ("West Bengal", "Barddhaman"): ("West Bengal", "Bardhaman"),
    ("West Bengal", "Medinipur West"): ("West Bengal", "Paschim Medinipur"),
    ("West Bengal", "Medinipur East"): ("West Bengal", "Purba Medinipur"),
    ("West Bengal", "24 Paraganas North"): ("West Bengal", "North 24 Parganas"),
    ("West Bengal", "24 Paraganas South"): ("West Bengal", "South 24 Parganas"),
    ("Ladakh", "Leh Ladakh"): ("Ladakh", "Leh"),
    ("Andaman and Nicobar Islands", "Nicobars"): ("Andaman and Nicobar Islands", "Nicobar"),
    ("Andaman and Nicobar Islands", "N & M Andaman"): ("Andaman and Nicobar Islands", "North and Middle Andaman"),
    **{
        ("Andhra Pradesh", name): ("Telangana", name)
        for name in (
            "Adilabad", "Hyderabad", "Karimnagar", "Khammam", "Mahabubnagar", "Medak",
            "Nalgonda", "Nizamabad", "Ranga Reddy", "Warangal",
        )
    },
    ("Jammu and Kashmir", "Leh"): ("Ladakh", "Leh"),
    ("Jammu and Kashmir", "Kargil"): ("Ladakh", "Kargil"),
}

_ALIASES = {(key(s), key(d)): (key(ns), key(nd)) for (s, d), (ns, nd) in DISTRICT_ALIASES.items()}
_AMBIGUOUS = {
    (key("West Bengal"), key(name)) for name in ("Medinipur", "Midnapore", "24 Parganas", "Dinajpur")
}


def state_name(value):
    return STATE_ALIASES.get(key(value), str(value).strip().title())


def code(value):
    try:
        number = float(value)
        if number > 0 and number.is_integer():
            return str(int(number))
    except (TypeError, ValueError):
        pass
    return ""


@dataclass(frozen=True)
class District:
    id: str
    state: str
    name: str
    latitude: float | None = None
    longitude: float | None = None
    geometry: object = None
    lgd: str = ""

    @property
    def has_coordinates(self):
        return self.latitude is not None and self.longitude is not None


class Registry:
    def __init__(self, districts):
        self.districts = {district.id: district for district in districts}
        self.names = {(key(d.state), key(d.name)): d.id for d in self.districts.values()}
        self.lgd = {d.lgd: d.id for d in self.districts.values() if d.lgd}
        self.states = {}
        for state, name in self.names:
            self.states.setdefault(state, []).append(name)

    def match(self, state, district, lgd=None, *, fuzzy=False):
        state = key(state_name(state))
        district = key(district)
        original = (state, district)
        target = _ALIASES.get(original, original)
        district_id = self.lgd.get(code(lgd))
        if district_id and key(self.districts[district_id].state) in {state, target[0]}:
            return district_id, "lgd"
        if original in _AMBIGUOUS:
            return None, "ambiguous"
        if target in self.names:
            return self.names[target], "exact" if original == target else "alias"
        if original in self.names:
            return self.names[original], "exact"
        if fuzzy and len(target[1]) >= 5:
            candidates = self.states.get(target[0], [])
            scores = sorted(
                ((SequenceMatcher(None, target[1], name, autojunk=False).ratio(), name) for name in candidates),
                reverse=True,
            )
            if scores and scores[0][0] >= 0.87 and (len(scores) == 1 or scores[0][0] - scores[1][0] >= 0.07):
                return self.names[(target[0], scores[0][1])], "fuzzy"
        return None, "unmatched"

    @cached_property
    def spatial_index(self):
        districts = [d for d in self.districts.values() if d.geometry is not None]
        return districts, STRtree([d.geometry for d in districts])

    def locate(self, latitude, longitude):
        districts, tree = self.spatial_index
        candidates = tree.query(Point(longitude, latitude), predicate="covered_by")
        # Adjacent polygons may share a border. Resolve those ties deterministically.
        return min((districts[int(index)] for index in candidates), key=lambda d: d.id, default=None)


def read_boundaries(path: Path):
    districts = []
    with shapefile.Reader(str(path), encodingErrors="replace") as source:
        for row in source.iterShapeRecords():
            properties = {k.casefold(): v for k, v in row.record.as_dict().items()}
            state = state_name(properties["stname"])
            name = str(properties["dtname"]).strip().title()
            lgd = code(properties.get("dist_lgd"))
            district_id = f"lgd-{lgd}" if lgd else f"{key(state)}-{key(name)}"
            geometry = make_valid(shape(row.shape.__geo_interface__))
            if geometry.is_empty:
                districts.append(District(district_id, state, name, lgd=lgd))
                continue
            center = geometry.centroid
            districts.append(
                District(district_id, state, name, center.y, center.x, geometry.simplify(0.002, preserve_topology=True), lgd)
            )
    # Keep display names current for documented renames in the source boundary vintage.
    candidates = {(key(d.state), key(d.name)) for d in districts}
    renamed = []
    labels = {(key(s), key(d)): value for (s, d), value in DISTRICT_ALIASES.items()}
    for district in districts:
        original = key(district.state), key(district.name)
        new = _ALIASES.get(original)
        if new and new != original and new not in candidates and new[0] == original[0]:
            renamed.append(replace(district, name=labels[original][1]))
        else:
            renamed.append(district)
    return Registry(renamed)
