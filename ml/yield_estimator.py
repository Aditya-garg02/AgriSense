"""Candidate models, time-held-out scoring, and split-conformal intervals."""

from dataclasses import dataclass
from math import ceil

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from ml.features import YIELD_CATEGORICAL, YIELD_NUMERIC, model_frame

CANDIDATES = ("Ridge", "RandomForest", "LightGBM", "CatBoost")
COVERAGE = 0.90


def _specification(name, trial, jobs):
    if name == "Ridge":
        return Ridge(alpha=trial.suggest_float("alpha", 0.1, 50, log=True), solver="lsqr")
    if name == "RandomForest":
        return RandomForestRegressor(
            n_estimators=trial.suggest_int("n_estimators", 60, 110, step=10),
            max_depth=trial.suggest_int("max_depth", 12, 20),
            min_samples_leaf=trial.suggest_int("min_samples_leaf", 5, 18),
            max_features=trial.suggest_float("max_features", 0.65, 1.0),
            max_samples=0.65, n_jobs=jobs, random_state=42,
        )
    if name == "LightGBM":
        return LGBMRegressor(
            n_estimators=trial.suggest_int("n_estimators", 180, 500, step=40),
            num_leaves=trial.suggest_int("num_leaves", 24, 96),
            min_child_samples=trial.suggest_int("min_child_samples", 20, 80),
            learning_rate=trial.suggest_float("learning_rate", 0.045, 0.12, log=True),
            colsample_bytree=0.9, verbosity=-1, n_jobs=jobs, random_state=42,
        )
    from catboost import CatBoostRegressor

    return CatBoostRegressor(
        iterations=trial.suggest_int("iterations", 180, 420, step=40),
        depth=trial.suggest_int("depth", 5, 7),
        learning_rate=trial.suggest_float("learning_rate", 0.045, 0.14, log=True),
        l2_leaf_reg=trial.suggest_float("l2_leaf_reg", 2.0, 12),
        thread_count=jobs, random_seed=42, verbose=False, allow_writing_files=False,
        cat_features=YIELD_CATEGORICAL, has_time=True,
    )


@dataclass
class YieldEstimator:
    name: str
    estimator: object
    encoder: object = None
    encoded_to_feature: list | None = None
    background_mean: np.ndarray | None = None
    categories: dict | None = None
    threads: int = 4

    def _matrix(self, frame):
        features = model_frame(frame, YIELD_CATEGORICAL, YIELD_NUMERIC)
        if self.name == "LightGBM":
            for feature, categories in self.categories.items():
                features[feature] = pd.Categorical(features[feature], categories=categories)
        return self.encoder.transform(features) if self.encoder else features

    def fit(self, frame):
        features = model_frame(frame, YIELD_CATEGORICAL, YIELD_NUMERIC)
        target = np.log1p(frame["yield_t_ha"].to_numpy())
        if self.name in {"Ridge", "RandomForest"}:
            linear = self.name == "Ridge"
            encoding = OneHotEncoder(handle_unknown="ignore") if linear else OrdinalEncoder(
                handle_unknown="use_encoded_value", unknown_value=-1,
            )
            numeric = [("impute", SimpleImputer(strategy="median", keep_empty_features=True))]
            if linear:
                numeric.append(("scale", StandardScaler()))
            self.encoder = ColumnTransformer(
                [("cat", encoding, YIELD_CATEGORICAL), ("num", Pipeline(numeric), YIELD_NUMERIC)],
                sparse_threshold=1.0,
            )
            matrix = self.encoder.fit_transform(features)
            if linear:
                categories = self.encoder.named_transformers_["cat"].categories_
                self.encoded_to_feature = [
                    feature for feature, values in zip(YIELD_CATEGORICAL, categories) for _ in values
                ] + YIELD_NUMERIC
                self.background_mean = np.asarray(matrix.mean(axis=0)).ravel()
            else:
                self.encoded_to_feature = YIELD_CATEGORICAL + YIELD_NUMERIC
            self.estimator.fit(matrix, target)
        elif self.name == "LightGBM":
            self.categories = {name: sorted(features[name].unique()) for name in YIELD_CATEGORICAL}
            self.estimator.fit(self._matrix(features), target, categorical_feature=YIELD_CATEGORICAL)
        else:
            self.estimator.fit(features, target)
        return self

    def predict_log(self, frame):
        matrix = self._matrix(frame)
        if self.name == "CatBoost":
            return self.estimator.predict(matrix, thread_count=self.threads)
        return self.estimator.predict(matrix)

    def contributions(self, frame):
        matrix = self._matrix(frame)
        fields = self.encoded_to_feature or YIELD_CATEGORICAL + YIELD_NUMERIC
        if self.name == "LightGBM":
            values = self.estimator.predict(matrix, pred_contrib=True, num_threads=self.threads)[0, :-1]
        elif self.name == "CatBoost":
            from catboost import Pool

            values = self.estimator.get_feature_importance(
                Pool(matrix, cat_features=YIELD_CATEGORICAL), type="ShapValues", thread_count=self.threads,
            )[0, :-1]
        elif self.name == "Ridge":
            values = (matrix.toarray()[0] - self.background_mean) * self.estimator.coef_
        else:
            import shap

            values = shap.TreeExplainer(self.estimator).shap_values(matrix)[0]
        amounts = dict.fromkeys(fields, 0.0)
        for feature, value in zip(fields, values):
            amounts[feature] += float(value)
        return sorted(amounts.items(), key=lambda item: -abs(item[1]))[:5]


def tonnes(log_prediction):
    return np.maximum(np.expm1(log_prediction), 0.0)


def score_metrics(target, prediction):
    target = np.asarray(target)
    prediction = np.asarray(prediction)
    positive = target > 0
    return {
        "r2": float(r2_score(target, prediction)) if len(target) >= 2 and np.std(target) > 0 else None,
        "mae": float(mean_absolute_error(target, prediction)),
        "rmse": float(root_mean_squared_error(target, prediction)),
        "mape_pct": float(100 * np.abs((prediction[positive] - target[positive]) / target[positive]).mean()),
        "rows": len(target),
    }


def quantile(residuals):
    values = np.sort(np.asarray(residuals))
    rank = min(len(values), ceil((len(values) + 1) * COVERAGE)) - 1
    return float(values[rank])


def calibrate(estimator, frame):
    residuals = np.abs(np.log1p(frame["yield_t_ha"].to_numpy()) - estimator.predict_log(frame))
    by_crop = {
        crop: quantile(group.residual) for crop, group in frame.assign(residual=residuals).groupby("crop")
        if len(group) >= 150
    }
    return {"coverage": COVERAGE, "pooled": quantile(residuals), "by_crop": by_crop}


def train_yield(frame, release_frame, validation_year, calibration_start, test_start, trials, jobs):
    import optuna

    comparison_train = frame[frame["year"].lt(validation_year)]
    validation = frame[frame["year"].eq(validation_year)]
    calibration = frame[frame["year"].between(calibration_start, test_start - 1)]
    test = frame[frame["year"].ge(test_start)]
    if any(data.empty for data in (comparison_train, validation, calibration, test)):
        raise ValueError("Time validation requires a training period, a tuning year, a calibration period, and a test period.")
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    candidates = {}
    for name in CANDIDATES:
        print(f"Tuning {name} on crop year {validation_year}.", flush=True)

        def objective(trial):
            estimator = YieldEstimator(name, _specification(name, trial, jobs), threads=jobs).fit(comparison_train)
            prediction = tonnes(estimator.predict_log(validation))
            return mean_absolute_error(validation["yield_t_ha"], prediction)

        study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=42))
        study.optimize(objective, n_trials=trials)
        candidates[name] = {"validation_mae": float(study.best_value), "parameters": study.best_params}
        print(f"Yield tuning {name}: MAE {study.best_value:.4f} t/ha ({trials} trials).", flush=True)
    selected = min(candidates, key=lambda name: candidates[name]["validation_mae"])

    def estimator():
        trial = optuna.trial.FixedTrial(candidates[selected]["parameters"])
        return YieldEstimator(selected, _specification(selected, trial, jobs), threads=jobs)

    train = frame[frame["year"].lt(calibration_start)]
    fitted = estimator().fit(train)
    interval = calibrate(fitted, calibration)
    test_log = fitted.predict_log(test)
    prediction = tonnes(test_log)
    targets = test["yield_t_ha"].to_numpy()
    widths = test["crop"].map(interval["by_crop"]).fillna(interval["pooled"]).to_numpy()
    covered = (targets >= tonnes(test_log - widths)) & (targets <= tonnes(test_log + widths))
    per_crop = {}
    for crop, group in test.assign(prediction=prediction, covered=covered).groupby("crop"):
        per_crop[crop] = {**score_metrics(group["yield_t_ha"], group["prediction"]),
                          "interval_coverage": float(group["covered"].mean())}
    metrics = {
        "selected_model": selected,
        "candidates": candidates,
        "trials_per_candidate": trials,
        "tuning_year": validation_year,
        "training_years": [int(train["year"].min()), int(train["year"].max())],
        "calibration_years": [int(calibration["year"].min()), int(calibration["year"].max())],
        "test_years": sorted(map(int, test["year"].unique())),
        "train_rows": len(train), "calibration_rows": len(calibration),
        "overall": {**score_metrics(targets, prediction), "interval_coverage": float(covered.mean())},
        "per_crop": per_crop,
        "nominal_interval_coverage": COVERAGE,
    }
    print(f"Yield holdout {selected}: {metrics['overall']}", flush=True)
    # Deployment trains on every pre-calibration crop year. The last two
    # reported years remain separate so the serving interval has its own residuals.
    release_year = int(release_frame["year"].max()) - 1
    release = estimator().fit(release_frame[release_frame["year"].lt(release_year)])
    release_interval = calibrate(release, release_frame[release_frame["year"].ge(release_year)])
    metrics["release_calibration_years"] = [release_year, int(release_frame["year"].max())]
    return release, release_interval, metrics
