"""Retrieve the upstream, publicly released training inputs."""

import argparse
import hashlib
import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

from ml.paths import RAW

BOUNDARIES = (
    "https://raw.githubusercontent.com/abhatia08/india_shp_2020/"
    "48cff15a78936dd971814c8b6ae624ae2be0c440/district/in_district."
)
SOIL = (
    "https://raw.githubusercontent.com/khushbuphd504-hue/India-SHC-quality-assessment/"
    "019105b86640e7a95de7d355fbcf5c8a46ea8393/data/"
)
APY = "https://ckandev.indiadataportal.com/dataset/f2bbc28c-6c7c-462b-9064-ea4c4213d466/resource/"
LAND_USE = "https://ckandev.indiadataportal.com/dataset/8742251a-5ca1-483d-936a-f68306663cc9/resource/"
SOURCES = {
    "apy.csv": APY + "f980409d-49a2-42ae-9eb0-182365005c04/download/crop-wise-area-production-yield.csv",
    "apy_upag.csv": APY + "6f70d961-3a4f-4caa-b08f-f72f708791e1/download/cropwise-area-production-yield-upag.csv",
    "irrigated_area.csv": LAND_USE + "0fb99c18-a1f7-46f0-b40d-ddffca021319/download/crop-wise-irrigated-area.csv",
    "shc_district_cycles.csv": SOIL + "district_cycle_summary.csv",
    "shc_district_all.csv": SOIL + "district_allcycles_summary.csv",
    "soil_texture.csv": (
        "https://raw.githubusercontent.com/priyanshupriyank04/india-district-crop-dataset/"
        "50bcbc77cf0f0a47ab7c71d4398d33527c8d3fc6/data/processed/soil_features_district.csv"
    ),
    "ecocrop.parquet": "https://digital-atlas.s3.amazonaws.com/cdh/data/ecocrop/ecocrop.parquet",
    **{f"in_district.{ext}": BOUNDARIES + ext for ext in ("shp", "shx", "dbf", "prj")},
}


def fetch(filename: str, refresh: bool):
    path = RAW / filename
    url = SOURCES[filename]
    temporary = path.with_name(path.name + ".part")
    if refresh or not path.exists():
        try:
            with urlopen(Request(url, headers={"User-Agent": "AgriSense/1.0"}), timeout=60) as response:
                if response.headers.get_content_type() == "text/html":
                    raise ValueError("the publisher returned a web page")
                with temporary.open("wb") as output:
                    shutil.copyfileobj(response, output)
            if temporary.stat().st_size == 0:
                raise ValueError("the publisher returned an empty file")
            temporary.replace(path)
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"Could not download {url}. Save the source file at {path}. {exc}") from exc
        finally:
            temporary.unlink(missing_ok=True)
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    return filename, {"url": url, "bytes": path.stat().st_size, "sha256": digest}


def fetch_all(filenames=SOURCES, refresh=False):
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(pool.map(lambda name: fetch(name, refresh), filenames))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("sources", nargs="*", metavar="FILE", help="default: every source")
    args = parser.parse_args()
    unknown = set(args.sources) - SOURCES.keys()
    if unknown:
        parser.error(f"Unknown source files: {', '.join(sorted(unknown))}")
    print(json.dumps(fetch_all(args.sources or SOURCES, args.refresh), indent=2))


if __name__ == "__main__":
    main()
