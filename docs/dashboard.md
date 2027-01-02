# Phase 6 · Local traffic dashboard

[Portable dashboard](../Dashboard.html) · [React client](../web/src/main.jsx) · [API](../src/server.py) · [Decision rules](../src/console.py)

## A 90-second walkthrough

1. Download **Dashboard.html** with GitHub’s **Download raw file** action. Open the saved file in a current desktop browser. The page embeds React, Leaflet, fonts, the street graph and public data. No installation, keys or external tile requests are required.
2. In **Network**, compare 08:00 with 18:00 IST. Select a junction to compare its hourly profile with the city. The two blue context sites sit outside the road ranking. Export the 168 city and site aggregates as CSV.
3. In **Forecasts**, choose a held-out day and select **Biggest miss**. Compare the Ridge forecast, the historical estimate and the query count. The shaded interval is based on calibration errors. The plot leaves gaps when a quarter or its immediate predecessor is missing.
4. In **Cascade lab**, swap the road direction, move the time slider and switch to **Shared rush hour only**. See how two busy streets can share a peak without a meaningful cross-road signal.
5. In **Incident replay**, start at 18:00. Review the score and reveal the next 15 minutes. Then try 18:20. Godowlia ranks first while Sonarpura Road develops a sustained queue. Record your judgment and download the incident summary.

[![Illustrative miss at 18:20, with reasons, the review form and the next three readings](../assets/incident.jpg)](../Dashboard.html)

## Run with a persistent review journal

Use Python 3.12 and Node.js 22 or 24 from the project root. Create and activate a virtual environment first. The React build uses the Python standard library to read public artifacts. The API runs without the ML training packages.

```sh
python -m pip install -r requirements-dashboard.txt
npm --prefix web ci --no-fund --no-audit
npm --prefix web start
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). The start command builds both versions, then runs Uvicorn on loopback. After the initial install you can rebuild with `npm --prefix web run build` or restart the compiled app with `python -m src.server`. Restart after regenerating source data. Stop the server with Ctrl+C.

| Capability | Portable HTML | Local server |
|---|---|---|
| Maps, forecasts, cascade studies and review cases | Embedded public snapshot | Same public snapshot over HTTP |
| Review lifetime | Current page until reload | Local SQLite across restarts |
| Exports | Network CSV, day CSV and incident text | Same exports and full decision JSON |
| External traffic feeds | Off | Off |

The server serves only compiled assets and its API. Keep the server local. It has no user accounts or public deployment configuration. Reviews stay in the ignored `private/reviews.sqlite` database. Avoid personal details in notes. One verdict is accepted per versioned decision ID. Browser reloads preserve recorded reviews in server mode. The journal never feeds into model training.

## What each screen measures

- **Network** uses [historical area profiles](analysis.md) for samples with an endpoint within 500 metres of each approximate study anchor. Hours pool the 143 observed dates. A colored pin indicates extra travel time for a sample. Bands are below 20%, 20% to below 40%, and at least 40%. No individual street segment has an assigned traffic speed. The street network is © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL. The river is schematic.
- **Forecasts** uses [Phase 4](forecast.md) held-out results derived from [Akbar et al.](https://doi.org/10.5281/zenodo.10499064), CC BY 4.0. The [replay file](../reference/replay.json) indexes each date by quarter slot. Rows contain slot, archived premium, Ridge estimate, hourly baseline, sample count, logistic probability and XGBoost probability. Probabilities concern a citywide premium of at least 30%. Run `python -m src.forecast` with ML dependencies to regenerate them.
- **Cascade lab** uses the [Phase 5 controlled simulations](cascade.md). Weight, half-life, uncertainty and model comparison describe the simulation alone.
- **Incident replay** uses a scripted evening to exercise the review process. Nothing imports field observations, provider keys or external traffic. The simulated follow-up is available on demand so reviewers can reproduce failures.

## Decision contract

The illustrative policy `evening-v1` uses nine five-minute cutoffs from 18:00 through 18:40 IST. The four base scores and report weights match the [original scenarios](../src/scenario.js). A fresh report adds its illustrative weight. Each contribution halves every 15 minutes and drops out at expiry. Reports may overlap. Restricted approaches, existing queues and approaches selected in the preceding 15 minutes are excluded. At exactly 15 minutes the cooldown ends. The highest remaining score of at least 32 earns the single review slot. Otherwise the system abstains. These invented scores are priority points.

At each cutoff, the selector only sees the current observation, available reports and earlier selections. The outcome uses the [same labeling rule](../src/labels.py) as field collection, with three open readings at +5, +10 and +15 minutes and two consecutive positives. Outcomes describe individual windows. Adjacent windows can refer to the same episode. They do not measure citywide accuracy.

## API

The [OpenAPI schema](http://127.0.0.1:8000/openapi.json) is available while the server runs.

| Route | Response |
|---|---|
| `GET /api/overview` | Street geometry, anchors, historical profiles, available dates and clocks |
| `GET /api/forecast?date=2019-10-05` | Available quarters for the selected holdout date |
| `GET /api/cascade` | Synthetic comparison results and study parameters |
| `GET /api/replay?at=18:20` | Current readings, restrictions and reports with age and expiry |
| `GET /api/watch?at=18:20&limit=1` | Ranked explanations, exclusions, policy version and decision ID |
| `GET /api/outcome?at=18:20` | Follow-up readings and per-window labels |
| `POST /api/reviews` | Append a verdict and server-generated UTC timestamp |
| `GET /api/reviews` | Local reviews, newest first |
| `GET /api/reviews/evening-v1-20/export` | Download a saved review with evidence and outcome |

Use the decision ID returned by the watch endpoint. Valid verdicts are `accept`, `dismiss` and `unverifiable`. Notes are optional and limited to 280 characters.

```json
{"decision_id":"evening-v1-20","verdict":"dismiss","note":"Check the southern approach."}
```

A repeated decision returns HTTP 409. Unknown records return 404 and invalid requests return 422. The local app rejects cross-origin review submissions.

## Verify

Install both requirement files for the complete Python suite. With Python Playwright and Chromium installed, run these commands. Set `CHROMIUM_PATH` to an existing Chromium executable if needed.

```sh
python -m unittest discover -s tests
node --test tests/scenario.test.js
npm --prefix web test
npm --prefix web run build
python scripts/browser_checks.py
python -m scripts.console_checks
```

The console tests start an isolated loopback server with a temporary database, exercise the portable file separately and reject unexpected external requests. Tests cover 1366, 390 and 320 pixel widths, time controls, forecast gaps, the negative cascade control, hit and miss replays, persistence and exports.
