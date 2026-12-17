# AgriSense

**District-level crop recommendations and yield forecasts for India.**

AgriSense combines crop records from DES and UPAg, NASA POWER climate normals, Soil Health Card surveys and FAO EcoCrop suitability ranges. Choose a state and district to plan a crop. Add hectares to estimate yield and total production.

**Public dashboard.** Plan crops and explore district maps, live weather, comparisons, and what-if scenarios. [Open AgriSense](https://aditya-garg02.github.io/AgriSense/)

**Run it locally.** Use the same dashboard and FastAPI backend on your computer. [Local setup](#quick-start)

[Quick start](#quick-start) · [Architecture](#architecture) · [API](#api) · [Model validation](#model-validation) · [District data](#district-dashboard-data) · [Training and deployment](#training-and-deployment) · [Screenshots](#screenshots)

![AgriSense field planner with searchable State and District inputs](docs/screenshots/planner.png)

## What you can do

- **Find suitable crops.** Get up to five ranked crops with a suitability explanation and a sourced sowing window. Area is optional.
- **Forecast a harvest.** Choose a crop, or use the three highest-ranked recommendations where local yield history is available. View tonnes per hectare, expected production, a prediction interval, a 10-year district trend and SHAP explanations.
- **Review or edit field conditions.** See the detected season, rainfall, temperature, humidity, soil pH, nutrients, texture and irrigation. The planner labels estimates and missing values. Advanced settings accept local measurements.
- **Use and share the results.** Compare market-based revenue and net profit, save districts and reports in this browser, and share the planner or comparison inputs by URL. Download a complete report with charts in English or Hindi.
- **Explore district harvest history.** Choose a crop and year on the India district map. Play the Yield Time Machine at 1× or 2×, rank districts or states, and open a district in the planner.
- **Plan a season.** Review the district's climate anomaly, seven-day forecast, crop calendar, soil gauges, similar districts and rotation options. Compare two districts or test temperature, rainfall and irrigation changes against the saved yield model.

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

Open the address printed by `run.py` once the terminal reports **Application startup complete**. It usually uses `http://127.0.0.1:8000/` and picks a free port if 8000 is busy. Keep the terminal running while using the dashboard. The launcher installs the locked frontend dependencies and builds the dashboard on first run. The repository includes the trained bundle and seeded climate cache for supported districts.

Select **Punjab → Ludhiana** to try a Rabi planner example. For a forecast, select **Predict Yield**, choose **Wheat**, enter **2.5 ha**, and set the season to **Rabi** in Advanced settings.

Try **District explorer** with Wheat to play the harvest history or use **Compare districts** to run the same crop, season and area for Ludhiana and Amritsar. On the report, set a cost per hectare to rank available crops by expected net profit.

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
    Prepare --> APY[("Processed APY and district geometry")]
    APY --> API
    Markets[("Agmarknet monthly prices and MSP")] --> API
    Live["Open-Meteo, NASA POWER and optional MODIS"] --> API
    API <--> UI["React and Vite dashboard"]
```

- `data/raw` and `data/processed` hold source downloads, coverage reports and the persistent climate cache.
- `ml` implements data joins, feature construction, model fitting and inference. `models/agrisense` contains the model bundle, evaluation metrics and [model card](models/agrisense/MODEL_CARD.md).
- `backend` exposes the API and serves the production frontend. `frontend` contains the React, Tailwind, Framer Motion and Recharts app.
- `tests` covers source cleaning, lag timing, climate conversion, API validation and real-model sanity checks. `notebooks/validation.ipynb` reads the saved evaluation.
- To revisit the original Tkinter app, run `python train_models.py` followed by `python gui.py`. The original browser demo is also available in the repository. [Browser demo source](docs/index.html)

## API

While the app is running locally, add `/docs` to the address printed by the launcher for interactive API documentation, request schemas, and validation ranges. The built dashboard and the API share one origin.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Model readiness and latest APY crop year |
| GET | `/api/states` | Available states and union territories |
| GET | `/api/districts?state=Punjab` | Districts in the selected state |
| GET | `/api/district-profile?state=Punjab&district=Ludhiana` | Current season, local conditions and crops with yield history |
| POST | `/api/recommend` | Up to five ranked crops with suitability checks and sowing windows |
| POST | `/api/predict-yield` | Per-hectare and total yield, interval, prior harvests and SHAP explanations |
| POST | `/api/locate` | Resolve coordinates against local district polygons |
| GET | `/api/map/catalog`, `/api/map/boundaries`, `/api/map/yields` | District geometry and observed annual APY records for the map and timeline |
| GET | `/api/insights/climate`, `/api/insights/weather`, `/api/insights/calendar` | Climate normals, matched-month rainfall anomaly, forecast and calendar |
| GET | `/api/insights/soil`, `/api/insights/risk`, `/api/insights/similar`, `/api/insights/ndvi` | Soil and fertilizer context, crop risk, comparable districts and optional satellite data |
| POST | `/api/insights/profit`, `/api/insights/simulate`, `/api/insights/rotation` | Compare crop profitability, rerun yield scenarios and rank rotations |

The following PowerShell example forecasts wheat for 2.5 hectares and overrides the district pH while keeping the other derived conditions.

```powershell
$agrisenseUrl = (Read-Host 'Paste the AgriSense address printed by run.py').TrimEnd('/')
$forecast = @{
    state = 'Punjab'
    district = 'Ludhiana'
    crop = 'Wheat'
    area = 2.5
    season = 'Rabi'
    overrides = @{ ph = 6.5 }
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Method Post `
    -Uri "$agrisenseUrl/api/predict-yield" `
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

## District dashboard data

| Feature | Source and coverage | Licence or reuse |
| --- | --- | --- |
| Map, Yield Time Machine, comparisons and yield history | 735 district polygons from the [2020 India district compilation](https://github.com/abhatia08/india_shp_2020). Cleaned [DES and UPAg APY records](https://ckandev.indiadataportal.com/dataset/area-production-yield-apy) cover crop years 1997–98 to 2024–25. | MIT for the boundary repository with underlying source notices. Open Data Commons Attribution for the APY extract. |
| Climate normals, rainfall anomaly and the climate-driven sky | [NASA POWER](https://power.larc.nasa.gov/docs/services/api/temporal/daily/). Monthly data cached for 1982–2025. Current-year observations are compared against the same months in the previous 20 years when all observations exist. | NASA open data. |
| Seven-day weather and sowing advice | [Open-Meteo Forecast API](https://open-meteo.com/en/docs). Updated live at the district centroid. Sowing alerts apply the documented app rule to the published forecast. | CC BY 4.0 data. The free hosted API is for non-commercial use. |
| Crop calendar and rotation | [DES crop calendars, 2024–25](https://nccd.gov.in/uploads/Agricultural_Statisitcs_at_a_Glance_2024_25_11da3cd37d.pdf#page=443), [ICAR cropping calendar, 2026](https://icar.org.in/sites/default/files/Circulars/India_BRICS_Agriculture_Report.pdf#page=6), and [ICAR-IIPR rotation research](https://www.icar-iipr.org.in/eco-efficient-farming/), accessed December 2026. Indicative national calendar windows are labeled. | Public government publications. The cited documents list no reuse licence. |
| Profit estimator and mandi trend | 20,345 [Agmarknet](https://ckandev.indiadataportal.com/dataset/1749d812-35b4-4635-ac29-dd3116ed31b0) district–crop–month aggregates across 525 districts and 22 crops. Source records cover 27 October 2025 through 31 May 2026. The [November 2026 MSP statement](https://desagri.gov.in/wp-content/uploads/2026/11/MSP-Statement_English.pdf) provides dated fallback prices where applicable. | ODC-BY mandi extract. Public government MSP statement with no reuse licence listed. |
| Soil Health Card, fertilizer and similar districts | [SHC district survey medians](https://doi.org/10.5281/zenodo.24269013) from 2015–26, including usable organic carbon for 659 districts, [RLBC Agricultural University thresholds](https://rlbcau.ac.in/wp-content/uploads/2026/02/Agri-Life-11th-Issue-English.pdf#page=32) and [ICAR-IISS district fertilizer rates](https://www.icar-ciah.org/include/pdf/advisory/2026/jun_2026/GFR_district_wise_03062026.pdf) published in June 2026. Nearest neighbours also use NASA climate and APY planted-area shares. | CC BY 4.0 for the SHC summaries. Public technical references for thresholds and doses. |
| Risk and What-If Simulator | Recent APY harvests, current NASA rainfall anomaly and the existing LightGBM/regression bundle. Raw APY reports include 1,186 matched observations with positive planted area and explicitly zero production and yield. | Same attribution as APY and NASA POWER. |
| Optional satellite vegetation trend | [NASA MODIS MOD13Q1 through ORNL DAAC](https://modis.ornl.gov/data/modis_webservice.html). Uses available 16-day composites within a small neighbourhood around the centroid. | NASA open data. The card is omitted when the provider is unavailable. |

**Observed yields.** The map divides total production by total cultivated area. Whole-year summaries are included only when a district, crop and year lack separately reported seasons. Explicit zero-production records with positive area count as zero yield. Empty districts stay grey. The legend uses one scale per crop across the timeline.

**Profit and risk.** The mandi sparkline shows a 12-month window ending at the latest available local quote, with gaps for unreported months. A recent district quote takes priority over a matching MSP. Profit uses the user's editable cost per hectare. The illustrative risk score weights yield volatility at 45%, the absolute rainfall anomaly at 30%, and unusually low or zero reported yields at 25%. It requires at least five harvest observations and a complete anomaly comparison. Historical loss signals describe reported yields and have no attributed cause.

**Soil and scenarios.** The district Soil Health Card displays measured survey medians, and the peer search compares soil properties measured in both districts. The fertilizer card gives an official N–P₂O₅–K₂O reference for matching crop and season entries from 11 Punjab districts. The simulator calls the published model with altered inputs and uses the original local conditions for its baseline. Features report **Data unavailable** when required observations or a valid reference are missing.

## Training and deployment

### Retrain, test and develop

Use the activated project environment or substitute the virtual environment's Python path from Quick start.

```sh
python train.py --download --prefetch --trials 4 --jobs 6
python -m pytest -q
```

Training downloads missing source files, preloads district climate history, and rebuilds `models/agrisense/bundle.joblib` and `metrics.json`. Run `python -m ml.sources --refresh` to refresh the raw files. For an offline rebuild, run `python train.py` with the source files and climate cache already present. The [validation notebook](notebooks/validation.ipynb) can inspect the saved metrics.

The exploration features use the existing processed APY file and the existing models. To regenerate only the dashboard's supplemental observations, use `python -m backend.companion` with the raw APY and SHC files already present. Run `python -m backend.market` to refresh the mandi aggregates from the public CSV. The provider's raw extract is roughly 800 MB and the repository includes the compact aggregation.

Use `python run.py --rebuild` to rebuild and serve the production dashboard after editing frontend code. For hot reload, use `python -m uvicorn backend.main:app --port 8000` in one terminal, then run `npm --prefix frontend ci` and `npm --prefix frontend run dev` in a second terminal. Open `http://127.0.0.1:5173` for the Vite development dashboard.

### Verification

The production planner scored **92/100 for mobile performance** and **100/100 for accessibility** in Lighthouse on 8 December 2026. The browser walkthrough covered keyboard map controls, live weather, the simulator, saved reports, shared comparisons, Hindi layout and PDF export. The Python tests cover the model, data pipeline, district endpoints, and startup with and without a frontend build.

### Host the built application

```sh
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python run.py --host 0.0.0.0 --port 8000
```

The district dashboard needs a Python-capable host with the model bundle and a writable `data/processed` directory for the SQLite cache. Point the hosting service's health probe at `/health` and serve the dashboard over HTTPS for browser geolocation. GitHub Pages hosts static HTML, CSS, and JavaScript. [GitHub Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)

### Publish the district dashboard on GitHub Pages

The Pages workflow builds the React dashboard in `frontend/`. Its published build sends prediction, map, weather, and comparison requests to the same FastAPI API used by the local dashboard. If FastAPI cannot retrieve the forecast, the weather card requests it directly from Open-Meteo using the district's public centroid.

1. Deploy the Docker application to a Python-capable host. The [Render blueprint](render.yaml) configures a free web service for this GitHub repository and allows requests from `https://aditya-garg02.github.io`. [Open the Render deployment](https://render.com/deploy?repo=https%3A%2F%2Fgithub.com%2FAditya-garg02%2FAgriSense)
2. Once the deployed service reports `model_ready: true` at `/health`, set the GitHub Actions repository variable `AGRISENSE_API_ORIGIN` to its HTTPS origin. If you use another host, set `AGRISENSE_ALLOWED_ORIGINS` on FastAPI to the origin of your Pages site.
3. Under **Settings → Pages**, select **GitHub Actions** as the publishing source. Run **Publish AgriSense dashboard** under **Actions**. The workflow verifies the API and its cross-origin response before publishing the frontend.

| Setting | Effect |
| --- | --- |
| `AGRISENSE_OFFLINE=1` | Use the local climate cache and skip public weather, current-year rainfall and satellite requests. |
| `AGRISENSE_ALLOWED_ORIGINS` | Comma-separated allowlist for separate frontend origins. Defaults to the local Vite origins. |
| `--host`, `--port` | Set the bind address or require a fixed port. The launcher defaults to `127.0.0.1` and prefers port `8000`. |
| `--rebuild` | Rebuild the frontend before serving. |

## Screenshots

### District explorer and Yield Time Machine

![District explorer with the crop-year timeline and yield ranking](docs/screenshots/district-explorer.png)

![Animated Yield Time Machine](docs/screenshots/yield-time-machine.gif)

### District report and What-If Simulator

![Climate, seven-day weather and district planning cards](docs/screenshots/district-insights.png)

![Animated What-If Simulator re-running the saved yield model](docs/screenshots/what-if-simulator.gif)

[Open a still frame of the What-If Simulator](docs/screenshots/what-if-dashboard.png).

### District comparison

![Side-by-side comparison of two districts](docs/screenshots/district-comparison.png)

### Desktop and mobile forecasts

![Desktop yield dashboard with a Ludhiana wheat forecast](docs/screenshots/yield-dashboard.png)

![Mobile yield dashboard in dark mode](docs/screenshots/mobile-yield.png)

The dashboard hero is an illustrative field scene generated with the built-in ImageGen tool. [Saved WebP](frontend/public/fields-at-dawn.webp)

<details>
<summary>ImageGen prompt</summary>

> Use case: photorealistic-natural. Asset type: ultra-wide hero photograph for an Indian agriculture dashboard. Elevated natural editorial landscape of a real-looking patchwork of green and golden farm fields in northern India, seen from a low drone at the edge of the fields, with gently diagonal planted rows leading toward a hazy tree line. Concentrate the sharpest field detail in the right half, with darker green foliage and visual breathing room on the left for interface text. Restrained deep forest greens, soft natural lime, warm daylight near sunrise and realistic haze. Wide horizontal composition with mostly farmland and a narrow strip of sky, suitable for a 3:1 crop. No people, vehicles, text, graphic overlays, logos or watermarks.

</details>
