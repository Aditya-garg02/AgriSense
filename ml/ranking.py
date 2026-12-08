"""Area-share classifier and EcoCrop reranking."""

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.model_selection import GroupShuffleSplit

from ml.crops import suitability
from ml.features import CONTEXT_CATEGORICAL, CONTEXT_NUMERIC, model_frame

GROUP = ["district", "season", "year"]


class CropRanker:
    def __init__(self, jobs):
        self.categories = {}
        self.model = LGBMClassifier(
            n_estimators=140, num_leaves=23, learning_rate=0.09, max_bin=63,
            min_child_samples=30, reg_lambda=0.3, n_jobs=jobs, random_state=42, verbosity=-1,
        )

    @property
    def classes_(self):
        return self.model.classes_

    def _features(self, frame):
        features = model_frame(frame, CONTEXT_CATEGORICAL, CONTEXT_NUMERIC)
        for field, categories in self.categories.items():
            features[field] = pd.Categorical(features[field], categories=categories)
        return features

    def fit(self, frame):
        self.categories = {field: sorted(frame[field].dropna().unique()) + ["Unreported"]
                           for field in CONTEXT_CATEGORICAL}
        self.model.fit(self._features(frame), frame["crop"], sample_weight=frame["share"],
                       categorical_feature=CONTEXT_CATEGORICAL)

    def predict_proba(self, frame):
        return self.model.predict_proba(self._features(frame), num_threads=2)


def rank_with_priors(crops, probabilities, conditions, priors):
    irrigation = conditions.get("irrigation")
    is_irrigated = irrigation is not None and irrigation >= 0.65
    ranked = []
    for crop, probability in zip(crops, probabilities):
        if crop not in priors or probability < 0.003:
            continue
        ecological, reasons = suitability(priors[crop], conditions, is_irrigated)
        if ecological > 0:
            ranked.append((crop, probability * ecological, reasons))
    total = sum(score for _, score, _ in ranked)
    return [(crop, score / total, reasons) for crop, score, reasons in sorted(ranked, key=lambda x: -x[1])]


def evaluate_ranker(fitted, groups, priors):
    features = model_frame(groups, CONTEXT_CATEGORICAL, CONTEXT_NUMERIC)
    probability = fitted.predict_proba(features)
    classes = fitted.classes_
    observed = groups["crop"].to_numpy()
    baseline = np.argsort(-probability, axis=1)[:, :3]
    scores = {"model_top_1": float(np.mean(classes[baseline[:, 0]] == observed)),
              "model_top_3": float(np.mean((classes[baseline] == observed[:, None]).any(axis=1)))}
    hits = [0, 0]
    no_candidates = 0
    for target, probs, values in zip(observed, probability, features.to_dict("records")):
        order = [crop for crop, _, _ in rank_with_priors(classes, probs, values, priors)]
        hits[0] += target in order[:1]
        hits[1] += target in order[:3]
        no_candidates += not order
    return {**scores, "top_1": hits[0] / len(groups), "top_3": hits[1] / len(groups),
            "no_candidates": no_candidates, "test_samples": len(groups)}


def train_ranker(apy, contexts, priors, jobs):
    crop_years = apy[apy["year"].ge(apy["year"].max() - 8)
                     & apy["crop"].isin(priors) & apy["season"].ne("Whole Year")].copy()
    crop_years = crop_years.merge(contexts, on=GROUP, validate="many_to_one")
    crop_years["share"] = crop_years["area"] / crop_years.groupby(GROUP)["area"].transform("sum")
    groups = crop_years.sort_values(["share", "crop"], ascending=[False, True]).drop_duplicates(GROUP)
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    train, test = next(splitter.split(groups, groups=groups["district"]))
    train_ids = set(groups.iloc[train]["district"])
    test_ids = set(groups.iloc[test]["district"])
    assert not train_ids & test_ids
    training = crop_years[crop_years["district"].isin(train_ids)]
    fitted = CropRanker(jobs)
    print(f"Fitting district-grouped LightGBM classifier on {len(training):,} acreage-weighted rows.", flush=True)
    fitted.fit(training)
    scores = evaluate_ranker(fitted, groups.iloc[test], priors)
    scores.update(train_districts=len(train_ids), test_districts=len(test_ids),
                  classes=len(fitted.classes_), train_groups=len(train))
    # All districts can contribute acreage to the deployed model after evaluation.
    print(f"Recommendation holdout top-1 {scores['top_1']:.3f}, top-3 {scores['top_3']:.3f}.", flush=True)
    fitted.fit(crop_years)
    return fitted, scores
