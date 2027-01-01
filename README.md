# KashiFlow · Varanasi Traffic

**Self Project · Harshit Singh**  
Traffic queue early warning for the approaches to Varanasi’s old city  
**Phase 2 · Data collection** — Verified historical aggregates, a SQLite pipeline and a mobile observation form. No live queue prediction or measured traffic reduction.

[Traffic data sources](docs/sources.md) · [Collection guide](docs/collection.md) · [Field log](FieldLog.html) · [Project plan](docs/plan.md)

## Problem statement

During a busy evening near Dashashwamedh Ghat, people leave on foot, vehicles wait for pickups and parking access may change. A queue that grows back to an upstream junction can delay residents long before a driver reaches the riverfront. A reviewer with time to check one location needs to know where to look next.

**Can we identify which open approach near Godowlia will develop a sustained vehicle queue in the next 15 minutes, using only information available now?**

The [local mobility handbook](https://sustainablecitieschallenge.org/sites/default/files/2024-08/Varanasi%20-%20Entrant%20Handbook%20%282%29.pdf#page=12) describes the narrow lanes in the two precincts. [Seasonal restrictions](https://www.amarujala.com/amp/uttar-pradesh/varanasi/the-route-to-vishwanath-temple-and-dashashwamedh-ghat-is-for-pedestrians-only-varanasi-news-c-20-vns1021-1485796-2026-07-30) and [staged access plans](https://timesofindia.indiatimes.com/city/varanasi/three-phase-traffic-plan-enforced-in-kashi-for-new-year-celebrations/articleshow/137208554.cms) make the distinction between an empty road and a restricted road critical. [Existing city pilots](https://toyotamobilityfoundation.org/news/pressrelease01292026) already study crowd density and navigation. This project will test whether pedestrian dispersal and parking queues improve road warnings over time-of-day patterns alone.

[![Study map of four road approaches and two context sites around Godowlia](assets/pilot.svg)](data/sites.geojson)

[Open the geographic map](data/sites.geojson) · [Review coordinate sources](docs/plan.md#map-provenance)

The first paired study covers **Girjaghar and Godowlia**. Benia Bagh parking and Dashashwamedh Ghat provide possible advance signals. Maidagin and Sonarpura Road are expansion sites. Points are approximate. Dashed links show relationships to test. The river is schematic. This map provides no routing or live traffic advice.

## What the historical data shows

![Historical travel-time premium across hours in Varanasi](assets/profile.svg)

Across **137,592 historical route queries on 143 dates in 2019**, the largest extra travel time relative to the archive’s no-traffic estimate was **33.43% during the 18:00 hour**. That makes the evening a useful first observation window. The query sample cannot tell us today’s traffic conditions.

| Source | Included evidence | Use |
|---|---:|---|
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

```sh
python3 -m unittest discover -s tests -v
node --test tests/scenario.test.js
```

Use Node.js 20+ for the scenario tests. The standalone HTML embeds the scenario logic and map. After editing them, run `python3 build.py` with Pandoc available to refresh the report.

## Research and roadmap

- [Winning codebase review](docs/winner.md) — Gridlock Oracle’s models, dashboard, evaluation and limits.
- [Varanasi strategy](docs/plan.md) — Field protocol, technical architecture, GitHub backlog and promotion criteria.
- [Original Bengaluru repository](https://github.com/kashishrai12/gridlock-oracle) · [Flipkart results](https://stories.flipkart.com/announcement/flipkart-and-bengaluru-traffic-police-bring-ai-innovators-together-to-tackle-the-citys-traffic-challenges)

KashiFlow is an independent personal project. It has no official connection to Flipkart, the winning team, police or municipal agencies. All study outcomes remain unverified until local observations are collected.
