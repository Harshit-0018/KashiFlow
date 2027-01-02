# KashiFlow · Varanasi Traffic

**Self Project · Harshit Singh**  
Traffic queue early warning for the approaches to Varanasi’s old city  
**Phase 6** · Explore historical Varanasi traffic, replay travel-time forecasts and investigate simulated queue warnings in one responsive React dashboard.

[**Download the offline dashboard**](https://github.com/Harshit-0018/KashiFlow/raw/refs/heads/main/Dashboard.html) · [90-second walkthrough](docs/dashboard.md) · [API and setup](docs/dashboard.md#api)

[![KashiFlow dashboard with an interactive map of Varanasi, junction rankings, travel-time estimates and hourly playback](assets/dashboard.jpg)](Dashboard.html)

Open the downloaded **Dashboard.html** in a browser. The file includes the street network, fonts and public data. No accounts, API keys or build steps are required. Try **Incident replay → 18:20 → Reveal next 15 minutes** to inspect a missed queue.

| View | What to explore | Evidence |
|---|---|---|
| Network | Hourly playback, six anchors, four ranked approaches and CSV export | 137,592 route queries from 2019 and an archived OpenStreetMap graph |
| Forecasts | Compare Ridge with the archive and find each day’s biggest miss | 2,515 held-out 15-minute intervals |
| Cascade lab | Reverse the assumed influence and compare it with a shared rush hour | Controlled Hawkes simulations |
| Incident replay | Inspect ranking reasons, reveal outcomes, review decisions and export summaries | Nine scripted decisions with a single review slot |

**Field status** · Live verification is on hold. Local queue prediction needs independent observations. All simulated results are labeled.

## Run the full stack locally

Use Python 3.12 in a virtual environment and Node.js 22 or 24. The local app adds a FastAPI backend and persistent SQLite review history. Portable reviews last until reload.

```sh
python -m pip install -r requirements-dashboard.txt
npm --prefix web ci --no-fund --no-audit
npm --prefix web start
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The dashboard uses no paid services or remote map tiles. See [the client](web/src/main.jsx), [API](src/server.py), [decision rules](src/console.py) and [integration tests](scripts/console_checks.py).

## Research and technical reports

[Cascade experiment](Cascade.html) · [Methods and results](docs/cascade.md) · [Simulated benchmarks](reference/cascade.json)

[Forecast replay](Forecast.html) · [Model results and methods](docs/forecast.md) · [Machine-readable results](reference/forecast.json)

[Traffic dashboard](Traffic.html) · [Network and baseline analysis](docs/analysis.md) · [TomTom setup](docs/tomtom.md)

[Traffic data sources](docs/sources.md) · [Collection guide](docs/collection.md) · [Field log](FieldLog.html) · [Project plan](docs/plan.md)

## Problem statement

During a busy evening near Dashashwamedh Ghat, people leave on foot, vehicles wait for pickups and parking access may change. A queue that grows back to an upstream junction can delay residents long before a driver reaches the riverfront. A reviewer with time to check one location needs to know where to look next.

**Can we identify which open approach near Godowlia will develop a sustained vehicle queue in the next 15 minutes, using only information available now?**

The [local mobility handbook](https://sustainablecitieschallenge.org/sites/default/files/2024-08/Varanasi%20-%20Entrant%20Handbook%20%282%29.pdf#page=12) describes the narrow lanes in the two precincts. [Seasonal restrictions](https://www.amarujala.com/amp/uttar-pradesh/varanasi/the-route-to-vishwanath-temple-and-dashashwamedh-ghat-is-for-pedestrians-only-varanasi-news-c-20-vns1021-1485796-2026-07-30) and [staged access plans](https://timesofindia.indiatimes.com/city/varanasi/three-phase-traffic-plan-enforced-in-kashi-for-new-year-celebrations/articleshow/137208554.cms) make the distinction between an empty road and a restricted road critical. [Existing city pilots](https://toyotamobilityfoundation.org/news/pressrelease01292026) already study crowd density and navigation. This project will test whether pedestrian dispersal and parking queues improve road warnings over time-of-day patterns alone.

[![Study map of four road approaches and two context sites around Godowlia](assets/pilot.svg)](data/sites.geojson)

[Open the geographic map](data/sites.geojson) · [Review coordinate sources](docs/plan.md#map-provenance)

The first paired study covers **Girjaghar and Godowlia**. Benia Bagh parking and Dashashwamedh Ghat provide possible advance signals. Maidagin and Sonarpura Road are expansion sites. Points are approximate. Dashed links show relationships to test. The river is schematic. This map provides no routing or live traffic advice.

## Can a queue at Girjaghar give Godowlia an early warning?

Download [Cascade.html](Cascade.html) using **Download raw file** and open it offline. Compare a simulated link with two roads that simply share a rush hour. Swap the direction and move the time slider to see how the effect fades.

[![KashiFlow synthetic experiment comparing planted and fitted effects for two roads](assets/cascade.jpg)](Cascade.html)

In the 365-day linked simulation, the network model detected the planted direction and outperformed both hourly and same-road models on 73 test days. It overestimated the half-life at 30 minutes versus the planted 15. The shorter study and both independent-road controls showed no reliable improvement.

The [five-minute evaluator](src/cascade.py) uses confirmed queue onsets, parking and dispersal reports. The [continuous Hawkes study](src/hawkes.py) needs separately verified event times. Neither has established real propagation between Varanasi junctions. See the [study guide](docs/cascade.md) for the evidence needed before field testing.

## What can we predict 15 minutes at a time?

Download [Forecast.html](Forecast.html) using **Download raw file** and open it locally. Choose a test date, inspect the forecast against the archive or jump to the biggest miss. The chart works offline.

[![Forecast replay for Varanasi with the 5 October 2019 forecast, archive estimates and error table](assets/forecast.jpg)](Forecast.html)

Across **2,515 held-out quarters on 29 dates**, Ridge predicted the citywide extra travel time with a mean absolute error of **4.37 percentage points**. XGBoost scored 4.39, the last interval 5.59 and the historical hour of day 5.85. The [study](docs/forecast.md) includes time splits, uncertainty, high-delay classification and feature comparisons. These results describe sampled route estimates from 2019.

The [separate queue evaluator](src/queue_model.py) tests whether local history, parking reports and pedestrian dispersal can help a reviewer pick one approach every five minutes. It enforces receipt times, a 15-minute cooldown and one match per queue. Actual queue accuracy remains unknown until timely field observations arrive.

With Python 3.12 in a virtual environment, run the following from the project root.

```sh
python -m pip install -r requirements-ml.txt
python -m src.forecast
python -m src.forecast --at 2019-10-05T18:00
python -m src.collect init
python -m src.queue_model
python -m src.cascade --demo
python -m src.cascade
```

## Interactive traffic atlas

Download [Traffic.html](Traffic.html) with GitHub’s **Download raw file** button. Open the file in your browser. Choose an hour to compare approaches, switch to the weekday heatmap, or select a mapped junction to inspect network distances. All historical views work offline without API keys.

[![KashiFlow travel-time dashboard showing the old-city network and evening approach ranking](assets/atlas.jpg)](Traffic.html)

The [network](reference/streets.json) uses © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL 1.0. It contains 705 junction nodes and 8,581 directed links. The [holdout study](docs/analysis.md) compares three citywide hourly baselines on 655 comparable hours. The hour-of-day reference averaged 4.70 percentage points of absolute error. The map combines 2019 area estimates and a 2027 street snapshot. It does not show live road conditions.

## Current traffic checks

**On hold pending an API key.** No live requests are required for Phase 4. Follow the [Freemium setup guide](docs/tomtom.md) before any TomTom request. The local sampler asks for a hidden key, enforces rolling limits and stops on the first provider failure. By default it stores attempt metadata only. No cloud schedule is enabled. Use the field log for ground truth.

```sh
python3 -m src.live --usage
python3 -m src.quality
```

## What the historical data shows

![Historical travel-time premium across hours in Varanasi](assets/profile.svg)

Across **137,592 historical route queries on 143 dates in 2019**, the largest extra travel time relative to the archive’s no-traffic estimate was **33.43% during the 18:00 hour**. That makes the evening a useful first observation window. The query sample cannot tell us today’s traffic conditions.

| Source | Included evidence | Use |
|---|---:|---|
| [Quarter-hour archive](reference/city_quarter.csv) | 13,210 observed quarters | Evaluate next-interval forecasts |
| [City history](reference/city_hour.csv) | 3,362 date-hour groups | Establish historical patterns |
| [Pilot vicinity](reference/site_hour.csv) | 12,763 queries with an endpoint near a study site | Explore six overlapping catchments |
| [Survey counts](reference/surveys.csv) | 140 category counts from two reports | Review historic traffic composition |
| [Field log](FieldLog.html) | No real field sessions yet | Collect independent 15-minute outcomes |

Historical queries come from [Akbar et al.](https://doi.org/10.5281/zenodo.10499064), CC BY 4.0, filtered and aggregated by KashiFlow. See the [source register](docs/sources.md) for methodology and limitations.

## Start the collection pipeline

From the repository root, Python 3.10+ can initialise and export the historical data offline.

```sh
python3 -m src.collect init
python3 -m src.collect status
python3 -m src.collect export
```

To refresh public map and weather context, run `python3 -m src.collect osm` and `python3 -m src.collect weather`. These commands require internet access and no API keys. Data stays in the ignored private directory. See [the runbook](docs/collection.md) for the optional archive rebuild, live preview and event imports.

## Try the offline prototype

Download and open **[KashiFlow.html](KashiFlow.html)** in a browser. Choose a scenario and change the age of the report. Compare the first road to check against an ordinary evening. All weights and scenarios are invented for software testing. The score is a ranking index, never a probability. No credentials, build or network connection are needed.

The demonstration adds a report-specific weight to each approach’s base score. The extra weight halves every 15 minutes. This illustrative parameter is independent of Bengaluru’s fitted model. [Scenario code](src/scenario.js) and [tests](tests/scenario.test.js) are included.

## Collect and label data

Download [FieldLog.html](FieldLog.html) and open it locally, or use a private copy of [the observation template](data/observations.csv). Follow the [field protocol](docs/plan.md). Export to the private directory and keep the tracked template empty.

```sh
python3 -m src.collect observations private/observations.csv
python3 -m src.collect export
```

At five-minute intervals, record whether a vehicle queue reaches the same upstream landmark. At an open and initially clear marker, two consecutive positive observations in the next 15 minutes define a new sustained queue. The tool keeps incomplete follow-up separate from negative outcomes.

## Run the tests

Install both Python requirement files and the web dependencies above before running the full suite. TomTom tests use local fixtures.

```sh
python3 -m unittest discover -s tests -v
node --test tests/scenario.test.js
npm --prefix web test
npm --prefix web run build
```

Use Node.js 20+ for the scenario tests. With Python Playwright and Chromium installed, run `python3 scripts/browser_checks.py` and `python -m scripts.console_checks` for desktop and mobile checks. Set CHROMIUM_PATH only if using a separate executable. Run `python3 -m src.network` and `python3 -m src.analysis` to reproduce the graph export and offline atlas. The standalone HTML embeds the scenario logic and map. After editing them, run `python3 build.py` with Pandoc available to refresh the report.

## Research and roadmap

- [Winning codebase review](docs/winner.md) — Gridlock Oracle’s models, dashboard, evaluation and limits.
- [Varanasi strategy](docs/plan.md) — Field protocol, technical architecture, GitHub backlog and promotion criteria.
- [Original Bengaluru repository](https://github.com/kashishrai12/gridlock-oracle) · [Flipkart results](https://stories.flipkart.com/announcement/flipkart-and-bengaluru-traffic-police-bring-ai-innovators-together-to-tackle-the-citys-traffic-challenges)

KashiFlow is an independent personal project. It has no official connection to Flipkart, the winning team, police or municipal agencies. Queue-warning performance and any impact on real journeys remain unverified.
