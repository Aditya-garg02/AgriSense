"""Monthly district quotes from the public Agmarknet extract."""

import argparse
from functools import cached_property
from urllib.request import Request, urlopen

import pandas as pd

from ml.crops import price_for
from ml.inference import crop_summary
from ml.locations import key
from ml.paths import PROCESSED

MARKET_URL = "https://ckandev.indiadataportal.com/dataset/1749d812-35b4-4635-ac29-dd3116ed31b0"
MARKET_CSV = MARKET_URL + "/resource/078fd1ea-dab6-4aca-aed9-3a4b8b2c761d/download/apmc-arrivals-and-prices-new-source.csv"
MARKET_FILE = PROCESSED / "mandi_monthly.parquet"
MARKET_CROPS = {
    "wheat": "wheat", "paddydhancommon": "rice", "paddydhangradea": "rice",
    "maize": "maize", "mustard": "mustard", "barleyjau": "barley", "barley": "barley",
    "bengalgramgramwhole": "gram", "bengalgramwhole": "gram", "pigeonpeaarhardalturwhole": "tur",
    "arharturwhole": "tur", "lentilmasurwhole": "lentil", "masurwhole": "lentil",
    "greengrammoongwhole": "moong", "blackgramurdbeanswhole": "urad", "groundnut": "groundnut",
    "bajrapearlmilletcumbu": "bajra", "bajra": "bajra", "jowarsorghum": "jowar",
    "ragifingermillet": "ragi", "soyabean": "soybean", "soybean": "soybean",
    "jute": "jute", "sugarcane": "sugarcane", "sesamumseed": "sesamum", "sesamum": "sesamum",
    "sunflower": "sunflower", "linseed": "linseed", "safflower": "safflower",
    "castorseed": "castor", "guarseed": "guar", "nigerseedramtil": "niger",
    "potato": "potato", "onion": "onion", "watermelon": "watermelon",
}


def build(catalog, stream):
    partials = []
    location_ids = {}
    commodities = {}
    columns = ["state_name", "district_name", "district_code", "date", "commodity_name", "modal_price", "price_unit"]
    for chunk in pd.read_csv(stream, usecols=columns, chunksize=160_000, low_memory=False):
        for commodity in chunk["commodity_name"].dropna().unique():
            if commodity not in commodities:
                commodities[commodity] = MARKET_CROPS.get(key(commodity))
        chunk["crop"] = chunk["commodity_name"].map(commodities)
        chunk["price"] = pd.to_numeric(chunk["modal_price"], errors="coerce")
        chunk = chunk.loc[chunk["crop"].notna() & chunk["price"].gt(0) & chunk["price_unit"].eq("Rs./Quintal")].copy()
        fields = ["state_name", "district_name", "district_code"]
        locations = chunk[fields].drop_duplicates()
        ids = []
        for state, district, code in locations.itertuples(index=False, name=None):
            row = (state, district, code)
            if row not in location_ids:
                location_ids[row] = catalog.match(*row, fuzzy=True)[0]
            ids.append(location_ids[row])
        locations["district"] = ids
        chunk = chunk.merge(locations, on=fields, validate="many_to_one")
        chunk["month"] = chunk["date"].astype(str).str[:7]
        partials.append(chunk.groupby(["district", "crop", "month"], as_index=False)["price"].agg(["sum", "count"]))
    grouped = pd.concat(partials).groupby(["district", "crop", "month"], as_index=False)[["sum", "count"]].sum()
    grouped["inr_per_quintal"] = grouped["sum"] / grouped["count"]
    return grouped.drop(columns="sum")


class Market:
    def __init__(self, path=MARKET_FILE):
        self.path = path

    @cached_property
    def quotes(self):
        if not self.path.is_file():
            return {}
        frame = pd.read_parquet(self.path)
        return {
            pair: rows[["month", "inr_per_quintal", "count"]].sort_values("month").to_dict("records")
            for pair, rows in frame.groupby(["district", "crop"])
        }

    def prices(self, district, crop, season, today):
        month = pd.Period(today, freq="M")
        quotes = {quote["month"]: quote for quote in self.quotes.get((district.id, crop), [])
                  if quote["month"] <= str(month)}
        end = pd.Period(max(quotes), freq="M") if quotes else month
        trend = [quotes.get(str(period), {"month": str(period), "inr_per_quintal": None, "count": 0})
                 for period in pd.period_range(end=end, periods=12, freq="M")]
        recent = [quote for quote in quotes.values() if quote["month"] >= str(month - 2) and quote["count"] >= 3]
        msp = price_for(crop, season, today.year)
        if recent:
            quote = recent[-1]
            reference = {**quote, "kind": "mandi", "source_url": MARKET_URL}
        elif msp:
            reference = {"kind": "msp", "inr_per_quintal": msp["inr_per_quintal"],
                         "marketing_season": msp["marketing_season"], "source_url": msp["source"]}
        else:
            reference = None
        return {"crop": crop_summary(crop), "trend": trend, "price": reference, "trend_source_url": MARKET_URL}


def main():
    import joblib

    from ml.paths import BUNDLE

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", help="Use a locally downloaded copy of the public Agmarknet extract")
    args = parser.parse_args()
    registry = joblib.load(BUNDLE)["registry"]
    stream = (open(args.csv, "rb") if args.csv else
              urlopen(Request(MARKET_CSV, headers={"User-Agent": "AgriSense/1.0"}), timeout=60))
    with stream:
        frame = build(registry, stream)
    temporary = MARKET_FILE.with_suffix(".part")
    frame.to_parquet(temporary, index=False)
    temporary.replace(MARKET_FILE)
    print(f"{len(frame):,} district-crop-month price aggregates, {frame.month.min()}–{frame.month.max()}.")


if __name__ == "__main__":
    main()
