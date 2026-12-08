from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
MODEL_DIR = ROOT / "models" / "agrisense"
CLIMATE_DB = PROCESSED / "power.sqlite3"
BUNDLE = MODEL_DIR / "bundle.joblib"
ARTIFACT_VERSION = 1
