"""Rebuild and evaluate the AgriSense model bundle from public source data."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import joblib

from ml.climate import PowerCache, india_today, warm_cache
from ml.data import log_iqr_limits, plausible_rows, prepare_data
from ml.features import HistoryBook, attach_history, build_contexts
from ml.paths import ARTIFACT_VERSION, BUNDLE, MODEL_DIR
from ml.ranking import train_ranker
from ml.sources import fetch_all
from ml.yield_estimator import train_yield


def train(*, download=False, prefetch=False, trials=4, jobs=6):
    if download:
        print(json.dumps(fetch_all(), indent=2), flush=True)
    apy, registry, soils, irrigation, priors, coverage = prepare_data()
    climate = PowerCache()
    if prefetch:
        warm_cache(registry, climate, india_today().year - 1)
    contexts = build_contexts(apy, registry, climate, soils, irrigation)
    coverage["climate"] = {
        "cached_grid_cells": len(climate.coverage()),
        "district_year_seasons_with_temperature": int(contexts["temperature"].notna().sum()),
        "district_year_seasons": len(contexts),
    }
    if not contexts["temperature"].notna().any():
        raise ValueError("Training requires NASA climatology. Run python -m ml.climate or train.py --prefetch.")
    print(f"Prepared {len(apy):,} APY rows and {len(contexts):,} district-year-season profiles.", flush=True)

    end = int(apy["year"].max())
    test_start, calibration_start, validation_year = end - 2, end - 4, end - 5
    limits = log_iqr_limits(apy[apy["year"].lt(validation_year)])
    filtered = apy[plausible_rows(apy, limits)].copy()
    coverage["APY"]["log_iqr_outliers_removed"] = len(apy) - len(filtered)
    ranker, rank_metrics = train_ranker(apy, contexts, priors, jobs)
    print(f"Recommendation held-out districts: {rank_metrics}", flush=True)
    print("Building yield lags from APY history available before each split.", flush=True)
    history = HistoryBook(filtered)
    base = filtered.merge(contexts, on=["district", "year", "season"], validate="many_to_one")
    eval_frame = attach_history(base, history, cutoffs=[(calibration_start, test_start - 1), (test_start, end)])
    release_frame = attach_history(base, history, cutoffs=[(end - 1, end)])
    order = ["year", "district", "crop", "season"]
    yield_model, interval, yield_metrics = train_yield(
        eval_frame.sort_values(order), release_frame.sort_values(order),
        validation_year, calibration_start, test_start, trials, jobs,
    )

    features = list(yield_model._matrix(release_frame.iloc[[0]]).shape)
    model_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    metrics = {"model_id": model_id, "data": coverage, "recommendation": rank_metrics, "yield": yield_metrics}
    bundle = {
        "schema": ARTIFACT_VERSION, "model_id": model_id, "registry": registry, "soils": soils,
        "irrigation": irrigation, "priors": priors, "history": history, "ranker": ranker,
        "yield_model": yield_model, "interval": interval, "metrics": metrics,
    }
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    temporary = BUNDLE.with_suffix(".part")
    joblib.dump(bundle, temporary, compress=3)
    temporary.replace(BUNDLE)
    metric_path = MODEL_DIR / "metrics.json"
    temporary_metrics = metric_path.with_suffix(".part")
    temporary_metrics.write_text(json.dumps(metrics, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    temporary_metrics.replace(metric_path)
    print(f"Published {BUNDLE.relative_to(Path.cwd())} ({features[-1]} yield-model inputs) and metrics.json.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="fetch missing upstream source files")
    parser.add_argument("--prefetch", action="store_true", help="populate or extend the local NASA POWER cache")
    parser.add_argument("--trials", type=int, default=4, help="Optuna trials per yield model")
    parser.add_argument("--jobs", type=int, default=6, help="threads used by each fitted estimator")
    args = parser.parse_args()
    if args.trials < 1 or args.jobs < 1:
        parser.error("--trials and --jobs must be positive.")
    train(download=args.download, prefetch=args.prefetch, trials=args.trials, jobs=args.jobs)


if __name__ == "__main__":
    main()
