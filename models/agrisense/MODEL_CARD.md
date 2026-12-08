# AgriSense model card

AgriSense estimates district-scale cropping patterns and yields for supported crop-and-season combinations in India. The release artifacts are `bundle.joblib` and `metrics.json`. The model reads these artifacts from the trusted local checkout. Rebuild them with `python train.py --download --prefetch`.

## Crop recommendation

Each training group is a district, crop year and season. The LightGBM multiclass classifier weights crops by their share of supported sown area within the group. Its inputs describe the state, season, climatology, Soil Health Card chemistry, topsoil texture and irrigation share. It uses the nine most recent available crop years. A held-out 20% of districts measures top-1 and top-3 recovery of the historically dominant crop.

Serving reweights the area-share scores with FAO EcoCrop temperature, annual rainfall and pH ranges. Absolute mismatches remove candidates, and irrigation information can temper dry-rainfall penalties. The displayed percent is the candidate's normalized score under this ranking. Local growing decisions also depend on the crop variety, water supply, planting date and economics. The model has historical planted-area labels, with no cost or profit targets.

## Yield

The target is `log1p(production tonnes / cultivated hectares)`. The model uses state, district, crop, season, year, log area, 15-year climate normals, soil characteristics, irrigation share, previous-year yield, the trailing three-year mean and the district-crop historical mean and median. A prior district-crop median fills a missing lag where available.

Optuna compares Ridge, RandomForest, LightGBM and CatBoost against the same pre-holdout tuning year by t/ha MAE. The final test uses crop years 2022–23 through 2024–25. Yield history stays fixed at the start of the test period so subsequent predictions cannot consume held-out APY outcomes. The group-level soil and chemistry snapshots use completed survey cycles. Climate normals only include calendar years before the row's crop year.

The 90% split-conformal interval uses log residuals from two years of calibration observations, per crop when at least 150 rows are available and pooled otherwise. `metrics.json` records realized test coverage overall and by crop. The deployed model uses its own two most recent calibration years. SHAP explanations attribute the model prediction on the log-yield scale and report contribution direction in the dashboard.

## Scope and limits

- The statistical unit is a district-crop observation. Farm hectares can be below the scale of APY cultivated areas. The per-hectare forecast has been evaluated on district observations. Total tonnes scale the forecast by the area entered in the planner.
- The weather features describe typical conditions. Unusually dry or wet seasons, changes in inputs or pests can affect harvests. The training data also spans a change of APY publication source for recent years.
- Soil measurements and historical crop reporting vary by district. The app shows the source and fallback for each derived condition and reports unavailability where district yield history is absent. A forecast needs at least one local observation for the crop and season in the previous 12 years. Perennial crops can use explicit Whole Year records.
- District boundary changes affect historical comparability. The geolocation catalog reflects its 2020 geometry snapshot and independently reported later APY districts.

[Data provenance and cleaning](../../DATA.md)
