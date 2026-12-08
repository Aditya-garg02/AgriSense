import calendar

import numpy as np
import pandas as pd

from ml.climate import detected_season, monthly_normals, parse_series, seasonal_values
from ml.data import clean_apy, log_iqr_limits, plausible_rows
from ml.features import HistoryBook
from ml.locations import District, Registry


def test_aliases_units_duplicates_and_invalid_apy_rows():
    registry = Registry([District("lgd-86", "Haryana", "Gurugram", lgd="86")])
    original = {
        "state_name": " HARYANA ", "district_name": "gurgaon", "district_code": None,
        "crop_name": "Cotton(Lint)", "season": " Kharif ", "year": "2018-2019",
        "area": 10.0, "production": 50.0, "yield": 5.0,
        "area_unit": "Hectare", "production_unit": "Tonnes",
    }
    observations = pd.DataFrame([
        original, original, {**original, "year": "2019-2020", "area": 0},
        {**original, "year": "2020-2021", "production": -3},
        {**original, "year": "2021-2022", "crop_name": "Coconut"},
        {**original, "year": "2022-2023", "season": "Total"},
    ])
    cleaned, report, matches = clean_apy(observations, registry, "DES")
    assert len(cleaned) == 1
    assert cleaned.iloc[0]["district"] == "lgd-86"
    assert cleaned.iloc[0]["yield_t_ha"] == 0.85
    assert report["nonpositive_or_missing_area_or_production"] == 2
    assert matches.iloc[0]["match_method"] == "alias"


def test_history_never_uses_same_year_or_later_held_out_targets():
    data = pd.DataFrame({
        "district": ["d"] * 5, "crop": ["wheat"] * 5,
        "season": ["Kharif", "Rabi", "Rabi", "Rabi", "Rabi"],
        "year": [2018, 2018, 2019, 2022, 2023],
        "area": [2, 2, 2, 2, 2], "production": [4, 8, 10, 400, 800],
    })
    history = HistoryBook(data)
    assert history.as_of("d", "wheat", 2019)["last_yield"] == 3
    assert history.as_of("d", "wheat", 2022)["last_yield"] == 4
    assert history.as_of("d", "wheat", 2023, cutoff=2022)["last_yield"] == 4
    assert history.trend("d", "wheat", "Rabi", 2022)[-1] == {"year": 2019, "yield_t_ha": 5.0}


def test_outlier_limits_fit_on_past_records():
    training = pd.DataFrame({"crop": ["wheat"] * 20, "yield_t_ha": np.linspace(2, 4, 20)})
    evaluation = pd.DataFrame({"crop": ["wheat", "wheat"], "yield_t_ha": [3.0, 1e5]})
    assert plausible_rows(evaluation, log_iqr_limits(training)).tolist() == [True, False]


def test_nasa_monthly_precipitation_units_and_as_of_normals():
    result = parse_series({
        "T2M": {"202402": 20, "202403": -999, "202413": 20},
        "RH2M": {"202402": 60, "202403": 60, "202413": 60},
        "PRECTOTCORR": {"202402": 2, "202403": 2, "202413": 2},
    })
    assert result == [(2024, 2, 20, 60, 58, 29)]
    series = [(year, month, 20, 60, 100, calendar.monthrange(year, month)[1])
              for year in range(2000, 2026) for month in range(1, 13)]
    normals = monthly_normals(series, 2024)
    assert len(normals) == 12 and all(month["last_year"] == 2023 and month["years"] == 15 for month in normals)
    assert seasonal_values(normals, "Rabi")["rainfall"] == 600
    assert seasonal_values(normals, "Rabi")["annual_rainfall"] == 1200
    assert [detected_season(month) for month in [2, 3, 6, 11]] == ["Rabi", "Zaid", "Kharif", "Rabi"]
