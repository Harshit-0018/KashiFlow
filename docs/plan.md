# From an offline demo to a credible Varanasi pilot

**Working name — KashiFlow** · Harshit Singh · Self Project · 2 January 2027

**Phase 6 update.** The React and Leaflet dashboard combines historical traffic, archived forecasts and two simulated studies. The FastAPI version adds an append-only local review journal. The portable preview retains reviews for one page session. Live traffic verification and real-world trials remain on hold.

**Phase 5 update.** The project tests directional queue signals on five-minute readings and fits Hawkes models separately to precise event times. The public experiment uses simulations with known effects and independent-road controls. Both field studies await observations.

**Phase 4 update.** The project now includes an offline forecast replay using 2019 route estimates. Separate field code compares logistic regression and boosted trees with review policies on five-minute observations. It is waiting for local field data. Live verification remains on hold. The backlog below describes the original development sequence.

## One decision for the first release

At five-minute intervals, choose **at most one approach to check** for a new sustained vehicle queue in the next 15 minutes. A reviewer can accept, dismiss or mark a suggestion as unverifiable. The first user is the project evaluator replaying a past evening. A future local operator would require a separate shadow trial.

The [Sustainable Cities Challenge handbook](https://sustainablecitieschallenge.org/sites/default/files/2024-08/Varanasi%20-%20Entrant%20Handbook%20%282%29.pdf#page=12) describes dense mixed use and narrow lanes around Godowlia and Dashashwamedh. [Varanasi’s existing pilots](https://toyotamobilityfoundation.org/news/pressrelease01292026) include crowd prediction, signage and wayfinding. [Sawan restrictions](https://www.amarujala.com/amp/uttar-pradesh/varanasi/the-route-to-vishwanath-temple-and-dashashwamedh-ghat-is-for-pedestrians-only-varanasi-news-c-20-vns1021-1485796-2026-07-30) and the [New Year plan reported on 1 January 2027](https://timesofindia.indiatimes.com/city/varanasi/three-phase-traffic-plan-enforced-in-kashi-for-new-year-celebrations/articleshow/137208554.cms) illustrate why access rules vary by occasion and vehicle class. The reports document policy context only. They cannot establish whether a queue formed.

The question for this project is whether **parking and pedestrian signals improve vehicle queue warnings** beyond the usual time of day and the current state of the road. A closed approach with no vehicles must not be interpreted as smooth traffic.

## Pilot design

| Location | Proposed role | Observation to collect |
|---|---|---|
| Girjaghar | First road target | Queue on one fixed approach toward Godowlia, with a surveyed upstream marker |
| Godowlia | Paired road target | Queue at an accessible inbound edge during open periods, with access status separately recorded |
| Benia Bagh | Context | Parking entry queue reaches a fixed boundary, or a verified full notice appears |
| Dashashwamedh Ghat | Context | Start of dispersal from a fixed observation point, separately from the scheduled event time |
| Maidagin | Extension | Test whether access changes alter lead time on the northern approach |
| Sonarpura Road | Extension | Hold out a southern approach to check generalisation before expansion |

**Start with one paired study.** Check the sightlines from a safe public position. If both queues cannot be observed reliably by one person, recruit a second observer or use approved aggregate counts. With only one observer, collect a single-site series and publicly scheduled events first. Defer cross-site claims until streams are synchronised. For parking, use a documented threshold such as a tail reaching the selected gate marker. For dispersal, record outward counts over fixed five-minute windows and define an onset rule on the pilot days before evaluation.

**Proposed sampling.** Plan two dry runs, then 14 ordinary evenings and at least four high-demand sessions, including weekends. Observe 17:00–20:00 IST every five minutes plus 15 minutes of follow-up. Capture quiet periods equally. Duplicate one session independently to measure agreement and revise unclear markers. This is a feasibility sample. Extend collection if few distinct queue episodes occur. Hold out a whole festival for a later challenge test if one is available.

## Data and ground truth

1. **Set the marker first.** Document a single travel direction, viewpoint, vehicle class and upstream landmark for each approach. Assign an approach ID and marker version. At each boundary record 1 if the slow or stationary queue extends to the marker and 0 if it falls short. Code obstructed views as unknown. Different markers start different series.
2. **Create a future label.** At time t the approach must be open and below the marker. Check t+5, t+10 and t+15. Two consecutive readings at the marker yield a positive label. Otherwise a complete open window is negative. Missing, obscured or restricted future readings make the outcome unknown. Already queued or closed starts are ineligible. This definition measures sustained queue reach, a proxy for spillback.
3. **Record context independently.** Store event time and first-known time separately. A scheduled event is a calendar feature. A verified dispersal observation is a separate event. Exclude a report received after the prediction time, even when the incident started earlier. Expire temporary notices. Keep event source, direction, mode and effective period auditable.
4. **Protect the field log.** Store private observations outside version control. Collect aggregate counts and status only. Exclude faces, registration plates, personal routes and raw video. Request anonymised five-minute queue, occupancy and restriction series from Varanasi Smart City or traffic authorities if available. This plan assumes no access to those feeds. Do not publish restricted data.
5. **Audit the denominator.** Summarise eligible, unknown and excluded windows by site, context and day. Report distinct queue episodes and the proportion of simultaneous monitoring across sites. Count one continuous queue once. An outage during the busiest evening can distort the result.

### Data templates in the repository

- `data/observations.csv` uses ISO 8601 timestamps with +05:30 on five-minute boundaries. Sites are god, gir, mai or son. Approach and marker version are fixed identifiers. Queue values are 0, 1 or unknown. Access is open, restricted or unknown for the observed class. Context is ordinary, ghat, parking, access_change, festival or unknown. Source is manual, approved_aggregate or synthetic. Separate sources into different files. Keep context annotations out of model inputs unless verified as known at t.
- `data/context.csv` is a proposed event log. Use a unique event ID, site code, kind, occurred/known/expiry timestamps in IST, verification state and source reference. Include ben and das for the two context sites. The label utility processes only observations. The collection CLI imports verified events and checks their availability at a cutoff. Phase 4 joins active verified reports to decision times using the recorded receipt timestamp.
- `data/sites.geojson` is a map of approximate study anchors. Fieldwork must replace these with surveyed observation points before operational testing.

## Engineering backlog

The week estimates cover development effort for one person. Collection can run longer. Do not advance model claims on a calendar deadline.

| Issue | Build | Acceptance test |
|---|---|---|
| 01 · Week 1 | Survey Girjaghar and Godowlia. Add a bilingual offline form, marker registry and CSV export. | Two complete sessions can be reloaded. Duplicates and missing views remain visible. |
| 02 · Weeks 1–3 | Import observations and dated context to SQLite. Add original receipt times, data checks and an event replay clock. | Hiding every row received after t leaves the forecast at t unchanged. Field records never mix with demonstrations. |
| 03 · Week 3 | Estimate hour and site base rates with smoothing. Compare to the latest sub-threshold queue trend if measured. | Produce a replay report with positive counts, false alerts per hour and missed episodes at one review slot. |
| 04 · Week 4 | Add regularised logistic regression with local calendar features, recent reports, parking and dispersal. Compare with a boosted tree if sample size supports it. | Show a time-split comparison. Remove each feature group in turn to reveal what changed. |
| 05 · Week 5+ | Test declining influence of recent events on named approaches. Fit a Hawkes model only with enough timestamped onsets. | Compare against a seasonal arrival model on held-out days. Disable the cascade component if there is no stable gain. |
| 06 · Week 6+ | Build a React and Leaflet replay with FastAPI, reasons, freshness, one review slot and outcome logging. | A reviewer can reproduce a miss, inspect why the approach ranked first and export a short incident summary. |
| 07 · After validation | Expand to Maidagin and Sonarpura Road. Run a silent prospective trial with permission. | Lock thresholds first, log all opportunities, publish failures and report results separately for ordinary and event periods. |

**Architecture.** The form writes local CSV. A Python ingestion job validates timestamps and loads SQLite. A feature job reads only records available at each cutoff. It sends a baseline or fitted score to the ranking policy. The API serves the recorded decision and evidence to the replay UI. An append-only review log stores confirmation separately from model features. The offline starter needs no server, paid feed or API key.

**Local replay API.** `GET /api/replay?at=18:20` returns simulated observations, restrictions and report ages. `GET /api/watch?at=18:20&limit=1` returns the ranked approaches, evidence, policy version and any abstention reason. The outcome is retrieved separately. `POST /api/reviews` stores the decision ID, verdict and optional note with a server timestamp. Keep the server local.

## Model and evaluation contract

**Baseline first.** Start with the historically busiest open approach for each time block, estimated on past days. Compare it with a fixed rotation and a version that uses only local queue history. Give all policies identical eligible approaches, alert limits and cooldowns. A 15-minute cooldown after a notification prevents repeated warnings for one queue.

**Cascade experiment.** For every source and target pair, calculate a decaying count of prior verified event onsets. Try 5, 15 and 30 minute half-lives on validation days. Use these as predictors of the separately labelled queue outcome. Fit directional effects only when paired data exist. For sparse five-minute observations use a discrete-time model. Reserve continuous-time Hawkes fitting for reliable event timestamps. Neither repeated samples of the same queue nor scheduled festivities count as independent incidents.

**Split before tuning.** Use rolling whole-day splits, with separate chronological training, tuning, calibration and final test blocks. Discard forecast windows crossing boundaries, fit aggregates on earlier records and retain an entire event day unseen. On a small sample report raw counts and refrain from probability claims. Use the same score scale and versioned policy in replay and serving.

**Primary result.** Match an alert to at most one new episode at the same site when the two confirming observations fall within its next 15 minutes. Count each episode once. Report the fraction of eligible episodes caught at least five minutes before the first positive reading, median lead time, missed episodes, unmatched alerts per monitored hour and abstention rate. Also report average precision and Brier score on complete windows for probabilistic models. Use paired day-level resampling for uncertainty when enough days exist.

**Promotion rule.** At the same review capacity, require improved episode recall over the strongest baseline without more false alerts per hour. Show the trade-off across thresholds. If day-level uncertainty includes no improvement or event-day performance deteriorates, keep the baseline and collect more evidence. No result from replay alone establishes minutes saved or citywide impact.

## Demo and expansion

In a 90-second walkthrough, start with an ordinary evening, add a parking report, then let it age. Show why the first check changes. In the field version, reveal the hidden next 15 minutes and compare the model with the baseline on that same evening. End with one false alarm and one missed queue. Only after this works should the project test additional corridors such as Lanka–BHU or Cantt–Sigra.

## Map provenance

The map uses a local north-up projection with rounded point placements. The river is schematic. Dashed connections are hypotheses about related observations, never verified travel paths. Two camera positions and nearby landmarks approximate the neighbourhoods. The map does not encode live congestion.

- [Godowlia](https://commons.wikimedia.org/wiki/File:Varanasi_258_-_Godowlia_Crossing_(45921768941).jpg) · Crossing vicinity · 25.30923° N, 83.00683° E
- [Girjaghar](https://commons.wikimedia.org/wiki/File:Church_crossing_with_St._Thomas_church_(21555536448).jpg) · Church crossing vicinity · 25.30960° N, 83.00556° E
- [Benia Bagh](https://www.convergence.co.in/public/images/electric_bus/Varanasi-EV-demand-assessment-%26-EVCI-network-planning.pdf#page=119) · Parking stand · 25.31481° N, 83.00409° E
- [Maidagin](https://www.geocords.com/place/13-maidagin-xing-kotwali-varanasi-uttar-pradesh-221001-india-192024/) · Crossing area · 25.31899° N, 83.01291° E
- [Sonarpura Road](https://in.near-place.com/india-post-office-madanpura-sonarpura-road-sonarpura-bhelupur-varanasi) · Madanpura post office area · 25.30178° N, 83.00466° E
- [Dashashwamedh Ghat](https://en.wikipedia.org/wiki/Dashashwamedh_Ghat) · Riverfront · 25.30717° N, 83.01034° E
