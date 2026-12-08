# AgriSense

**District-level crop recommendations and yield forecasts for India.**

AgriSense combines crop records from DES and UPAg, NASA POWER climate normals, Soil Health Card surveys and FAO EcoCrop suitability ranges. Choose a state and district to plan a crop. Add hectares to estimate yield and total production.

[Quick start](#quick-start) · [Architecture](#architecture) · [API](#api) · [Model validation](#model-validation) · [Training and deployment](#training-and-deployment) · [Screenshots](#screenshots)

![AgriSense field planner with searchable State and District inputs](docs/screenshots/planner.png)

## What you can do

- **Find suitable crops.** Get up to five ranked crops with a suitability explanation and a sourced sowing window. Area is optional.
- **Forecast a harvest.** Choose a crop, or use the three highest-ranked recommendations where local yield history is available. View tonnes per hectare, expected production, a prediction interval, a 10-year district trend and SHAP explanations.
- **Review or edit field conditions.** See the detected season, rainfall, temperature, humidity, soil pH, nutrients, texture and irrigation. The planner labels estimates and missing values. Advanced settings accept local measurements.
- **Use and share the results.** Estimate gross revenue from published MSP where applicable or enter a local price. Use the dashboard in English or Hindi, switch themes, locate your district and download a PDF.

## Quick start

Install **Python 3.12**, **Node.js 22.12 or later** and **Git**. Clone the repository and create a virtual environment.

```sh
git clone https://github.com/Aditya-garg02/AgriSense.git
cd AgriSense
python -m venv .venv
```

**Windows PowerShell**

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py
```

**macOS and Linux**

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Open [AgriSense](http://127.0.0.1:8000) and select **Punjab → Ludhiana** to try a Rabi planner example. For an explicit forecast, select **Predict Yield**, choose **Wheat**, enter **2.5 ha**, and set the season to **Rabi** in Advanced settings. The launcher installs the locked frontend dependencies and builds the dashboard on first run. The repository includes the trained bundle and seeded climate cache, so you can use supported districts offline after installing dependencies.

## Architecture

```mermaid
flowchart LR
    Raw["DES, UPAg, Soil Health Card, EcoCrop, boundaries"] --> Prepare["Data cleaning and joins"]
    NASA["NASA POWER"] --> SQLite[("Local SQLite climate cache")]
    Prepare --> Train["train.py"]
    SQLite --> Train
    Train --> Bundle["joblib model bundle and metrics.json"]
    Bundle --> API["FastAPI district profiles and inference"]
    SQLite --> API
    API <--> UI["React and Vite dashboard"]
```

- `data/raw` and `data/processed` hold source downloads, coverage reports and the persistent climate cache.
- `ml` implements data joins, feature construction, model fitting and inference. `models/agrisense` contains the model bundle, evaluation metrics and [model card](models/agrisense/MODEL_CARD.md).
- `backend` exposes the API and serves the production frontend. `frontend` contains the React, Tailwind, Framer Motion and Recharts app.
- `tests` covers source cleaning, lag timing, climate conversion, API validation and real-model sanity checks. `notebooks/validation.ipynb` reads the saved evaluation.
- To revisit the original Tkinter app, run `python train_models.py` followed by `python gui.py`. The [legacy GitHub Pages demo](https://aditya-garg02.github.io/AgriSense/) is served from `docs`. The refactored app uses the FastAPI server described above.

## API

Open the [interactive API documentation](http://127.0.0.1:8000/docs) for the full request schemas and validation ranges. The built dashboard and the API share one origin.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Model readiness and latest APY crop year |
| GET | `/api/states` | Available states and union territories |
| GET | `/api/districts?state=Punjab` | Districts in the selected state |
| GET | `/api/district-profile?state=Punjab&district=Ludhiana` | Current season, local conditions and crops with yield history |
| POST | `/api/recommend` | Up to five ranked crops with suitability checks and sowing windows |
| POST | `/api/predict-yield` | Per-hectare and total yield, interval, prior harvests and SHAP explanations |
| POST | `/api/locate` | Resolve coordinates against local district polygons |

The following PowerShell example forecasts wheat for 2.5 hectares and overrides the district pH while keeping the other derived conditions.

```powershell
$forecast = @{
    state = 'Punjab'
    district = 'Ludhiana'
    crop = 'Wheat'
    area = 2.5
    season = 'Rabi'
    overrides = @{ ph = 6.5 }
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Method Post `
    -Uri 'http://127.0.0.1:8000/api/predict-yield' `
    -ContentType 'application/json' -Body $forecast
```

Omit `crop` to use the top recommendations and omit `season` to use the India-local calendar. The API accepts the district ID from `/api/districts` or a district name. Soil nutrients use kg/ha, rainfall uses mm, and the irrigation override uses a fraction from 0 to 1. A valid request with insufficient local data returns an availability notice. Unknown locations return `404`, invalid inputs return `422`, and model startup failures return `503`.

## Model validation

The legacy measurements used random row splits and included mixed production units for yield. The new evaluation uses unseen districts for crop ranking and the latest three APY crop years for yield. These protocols measure different kinds of generalization.

| Metric | Legacy random split | Refactor evaluation |
| --- | ---: | ---: |
| Crop accuracy, top 1 | 99.3% | 63.2% |
| Crop accuracy, top 3 | 100% | 81.4% |
| Yield R² | 0.779 | 0.884 |
| Yield MAE | 26.81 mixed units | 0.98 t/ha |
| Yield RMSE | 428.10 mixed units | 5.32 t/ha |
| Yield MAPE | 49.60% over positive targets | 26.89% |
| Realized coverage, nominal 90% interval | — | 89.61% |

The crop pipeline ran on **150 held-out districts**. The LightGBM classifier alone reached 70.9% top-1 and 94.3% top-3. The table shows the recommendation scores after EcoCrop screening. Yield scoring used **38,500 observations** from crop years 2022–23 through 2024–25. Optuna selected LightGBM after four trials per model family.

- [Evaluation, model comparison and per-crop errors](models/agrisense/metrics.json)
- [Model card and supported use](models/agrisense/MODEL_CARD.md)
- [Data sources, licenses, coverage and cleaning rules](DATA.md)

## Training and deployment

### Retrain, test and develop

Use the activated project environment or substitute the virtual environment's Python path from Quick start.

```sh
python train.py --download --prefetch --trials 4 --jobs 6
python -m pytest -q
```

Training downloads missing source files, preloads district climate history, and rebuilds `models/agrisense/bundle.joblib` and `metrics.json`. Run `python -m ml.sources --refresh` to refresh the raw files. For an offline rebuild, run `python train.py` with the source files and climate cache already present. The [validation notebook](notebooks/validation.ipynb) can inspect the saved metrics.

Use `python run.py --rebuild` to rebuild and serve the production dashboard after editing frontend code. For hot reload, use `python -m uvicorn backend.main:app --port 8000` in one terminal, then run `npm --prefix frontend ci` and `npm --prefix frontend run dev` in a second terminal. [Open the Vite development dashboard](http://127.0.0.1:5173).

### Host the built application

```sh
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python run.py --host 0.0.0.0 --port 8000
```

Use a Python-capable host with the model bundle and a writable `data/processed` directory for the SQLite cache. Point the hosting service's health probe at `/health`. Serve the public dashboard over HTTPS for browser geolocation. The GitHub Pages link serves the earlier static demo from `docs/`.

| Setting | Effect |
| --- | --- |
| `AGRISENSE_OFFLINE=1` | Use the local climate cache and skip requests to NASA POWER. |
| `AGRISENSE_ALLOWED_ORIGINS` | Comma-separated allowlist for separate frontend origins. Defaults to the local Vite origins. |
| `--host`, `--port` | Change the launcher bind address or port. Defaults are `127.0.0.1` and `8000`. |
| `--rebuild` | Rebuild the frontend before serving. |

## Screenshots

The dashboard supports English and Hindi, light and dark themes, local recent searches, a shareable input link and downloadable result PDFs.

![Desktop yield dashboard with a Ludhiana wheat forecast](docs/screenshots/yield-dashboard.png)

![Mobile yield dashboard in dark mode](docs/screenshots/mobile-yield.png)

The dashboard hero is an illustrative field scene generated with the built-in ImageGen tool. [Saved WebP](frontend/public/fields-at-dawn.webp)

<details>
<summary>ImageGen prompt</summary>

> Use case: photorealistic-natural. Asset type: ultra-wide hero photograph for an Indian agriculture dashboard. Elevated natural editorial landscape of a real-looking patchwork of green and golden farm fields in northern India, seen from a low drone at the edge of the fields, with gently diagonal planted rows leading toward a hazy tree line. Concentrate the sharpest field detail in the right half, with darker green foliage and visual breathing room on the left for interface text. Restrained deep forest greens, soft natural lime, warm daylight near sunrise and realistic haze. Wide horizontal composition with mostly farmland and a narrow strip of sky, suitable for a 3:1 crop. No people, vehicles, text, graphic overlays, logos or watermarks.

</details>
