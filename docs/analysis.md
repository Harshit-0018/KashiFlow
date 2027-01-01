# Phase 3 · Historical traffic and road network analysis

Open [Traffic.html](../Traffic.html) locally in a browser. Choose a query hour, select a study point or ranked approach and switch the heatmap between six study areas and weekdays. No server, credentials or internet connection are required. The dashboard uses only the committed public inputs. The synthetic [scenario lab](../KashiFlow.html) remains separate.

## What the archive supports

The [source register](sources.md) documents the 137,592 research queries and filtering. The 2019 data contains estimated travel times over journeys. Site membership uses either endpoint within roughly 500 m. Several study areas overlap. The journey may spend most of its time away from the named site. This study cannot attribute a delay to a given street or prove an effect of pilgrimage, parking or road closures.

The heatmaps pool measurements by query hour. City weekday values use the supplied 2019 date. Site results pool all dates because the site file contains no date dimension. The speed estimate is 3.6 times total metres divided by total traffic seconds. The extra time percentage is 100 times the ratio of traffic seconds to no-traffic seconds minus 100. A negative value means the estimate beat its reference. Missing cells remain empty.

**18:00–18:59 IST** was the highest citywide extra-time hour in the archive. Road approaches with at least 30 queries are ranked by extra time. The threshold is a display rule. It does not establish statistical significance. The two context sites are excluded from this order.

| Study area | Queries | Extra time | Speed, km/h |
|---|---:|---:|---:|
| Girjaghar | 147 | 43.92% | 13.53 |
| Godowlia | 237 | 43.17% | 13.70 |
| Maidagin | 124 | 41.85% | 13.47 |
| Sonarpura Road | 106 | 38.42% | 13.77 |

Girjaghar and Godowlia differ by only 0.75 percentage points. Observe both together, including quiet comparison hours. Do not interpret this order as a reliable difference in actual queue risk.

## Graph construction

The snapshot uses © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the Open Database License 1.0. The derived [street database](../reference/streets.json) is distributed under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Its January 2027 geometry provides present-day geographic context. It does not reconstruct 2019 routing.

The road query includes complete ways touching the pilot box. The graph filters mapped motor access, some service subtypes, pedestrian paths, construction, explicit conditional access and unsupported one-way tags. It honours one-way and reverse directions and joins by node IDs. Nodes in different ways at the same coordinates stay distinct unless OSM connects them. The snapshot contains 537 of 595 queried ways, 4,189 nodes, 8,581 unique directed edges and 705 nodes with at least three distinct neighbours. Four weak components remain, with 4,151 nodes in the largest.

Each anchor uses the nearest qualifying junction within 150 m, or remains unmatched. Dijkstra computes shortest lengths using 100,500 metres per longitude degree and 111,200 per latitude degree. The map simplifies coordinates for display only. Distances exclude turn-restriction relations, time-varying access, temporary barricades, lane restrictions and traffic. The graph is for study design only.

To decode the street database, use longitude = 83 + x / 10,000,000 and latitude = 25.3 + y / 10,000,000. Each way stores OSM ID, direction (0 both, 1 forward, −1 reverse), major-road flag and ordered zero-based node indices. Index numbers are local to this snapshot.

## Chronological baseline experiment

Use the first 114 observed dates as training and the final 29 dates starting 5 October 2019 as a holdout. Rates for the fixed and hour-specific baselines use only training totals. The persistence baseline uses the immediately preceding observed clock hour, including earlier holdout observations as they become available. Compare the same 655 target hours across all methods. Skip missing preceding hours. Each eligible target hour has equal weight.

| Citywide travel-time estimate | Mean absolute error in percentage points |
|---|---:|
| Fixed training-period reference | 13.37 |
| Most recent clock hour | 4.85 |
| Historical hour of day | 4.70 |

The 0.15-point difference between the last two is small and may be unstable across periods. This exercise evaluates an hourly travel-time proxy. The project’s 15-minute queue task requires fresh, independent outcomes and a separate held-out evaluation.

## Reproduce the analysis

```sh
python3 -m src.network
python3 -m src.analysis
```

The first command exports directed edges to private/export/edges.csv. The second rebuilds Traffic.html and [the analytical summary](../reference/analysis.json). To deliberately refresh the OSM snapshot, run `python3 -m src.collect osm`, then `python3 -m src.network --refresh`. Review network changes and update snapshot-specific test expectations and documentation before publishing. The offline rebuild needs only Python 3.10+.

Data attribution follows [the register](sources.md). Aggregate query data was adapted from [Akbar et al.](https://doi.org/10.5281/zenodo.10499064) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
