# Phase 4 · Forecasts and queue warnings

**Two questions need different evidence.** The citywide study tests whether earlier route estimates can predict the next 15-minute interval. The field study asks which approach to check for a new sustained queue. A high route-time premium never becomes a positive queue label.

## Run locally

Use CPython 3.12 in a virtual environment. The models use CPU only. Install the pinned packages once. No API key, account or remote service is needed for the runs.

```sh
python -m pip install -r requirements-ml.txt
python -m src.forecast
python -m src.forecast --at 2019-10-05T18:00
python -m src.collect init
python -m src.queue_model
```

Open [Forecast.html](../Forecast.html) after downloading the raw file. Select a day and click a point, press the arrow keys on the slider or jump to the largest absolute miss on that date. For example, the first Saturday at 18:00 shows a 37.3% forecast against 23.5% in the archive. Just four queries contributed to that target.

The first forecast command retrains the models and rebuilds the dashboard and [report](../reference/forecast.json). The second uses the saved Ridge coefficients to explain one historical prediction without refitting. The intercept plus calendar, recent and seasonal terms sum to the prediction before rounding. Contributions depend on how features are encoded and do not identify causes.

## Historical backtest

The [quarter-hour table](../reference/city_quarter.csv) aggregates 137,592 Varanasi queries from [Akbar et al.](https://doi.org/10.5281/zenodo.10499064) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). See [source filters](sources.md). Slot 0 begins at midnight IST and slot 95 at 23:45. The optional command `python -m src.forecast --aggregate` rebuilds the table from an existing local Phase 2 archive. The pipeline checks query counts, distance and both durations against all 3,362 hourly groups.

At the start of each quarter, predict **100 × (sum of traffic seconds / sum of reference seconds − 1)** for the interval that follows. A 30% premium is an exploratory high-delay threshold. Each scored quarter carries equal weight. A negative premium is possible. The estimates reflect a changing sample of routes. They are neither measured trip times nor counts of vehicles.

- Use local time harmonics and weekday, four completed quarters and the same slot yesterday and last week. Each lag includes premium, sample size, aggregate speed and a presence indicator. Skip targets without the exact preceding quarter. Never bridge gaps by shifting row numbers.
- Assume completed archive intervals become available immediately. The study measures a next-interval forecast, with no guarantee of a full 15 minutes of advance notice. At each step the model can use earlier holdout measurements. It never refits on them.
- Use three expanding training checks of seven observed dates each, then choose the model and baseline with the lowest validation MAE. Fit feature scaling on training rows alone. Fit the interval width and classifier calibrations separately on the calibration block. The same final dates appeared in the earlier Phase 3 hourly study, so this is a retrospective comparison.

| 2019 block | Observed dates | Scored quarters | High delay |
|---|---:|---:|---:|
| Train · 13 Jun–5 Sep | 85 | 7,820 | 1,134 |
| Validation · 6–20 Sep | 15 | 1,392 | 232 |
| Calibration · 21 Sep–4 Oct | 14 | 1,289 | 287 |
| Test · 5 Oct–5 Nov | 29 | 2,515 | 466 |

Of 13,210 observed quarters, 194 lack the preceding quarter. Test errors below are in percentage points of extra travel time.

| Model | Validation MAE | Test MAE | Test RMSE |
|---|---:|---:|---:|
| Training median for the hour | 4.805 | 5.850 | 7.687 |
| Last quarter | 5.152 | 5.594 | 7.407 |
| **Ridge** | **3.934** | **4.370** | **5.875** |
| XGBoost | 3.942 | 4.390 | 5.930 |

Ridge reduced MAE by 1.48 points against the validation-selected hourly baseline. The paired 95% bootstrap interval for that reduction was 1.13–1.90 points over 2,000 resamples of whole test dates. Adjacent days can be correlated. The 0.02-point gap between Ridge and XGBoost gives little reason to prefer either on accuracy alone. The calibration residual band of ±9.80 points covered 91.65% of test quarters. Future coverage can change.

The largest feature effect came from recent history. Removing it raised XGBoost test MAE to 5.499. Removing the calendar raised MAE to 4.575 and removing yesterday and last week raised it to 4.419.

| High-delay model | Average precision ↑ | ROC AUC ↑ | Brier ↓ |
|---|---:|---:|---:|
| Training rate for the hour | 0.565 | 0.872 | 0.110 |
| Calibrated logistic regression | 0.744 | 0.939 | 0.078 |
| Calibrated XGBoost | 0.744 | 0.939 | 0.078 |

## Field evaluation

Use [the collection protocol](collection.md). The evaluator opens the field database read-only and writes only to `private/export/queue-manual.json`. Use `--source approved_aggregate` for a separate run. Keep each database to one fixed approach and marker per site per source. Avoid combining independent studies in one event log.

**Availability is strict.** An open, clear reading must already be in the database at the five-minute cutoff. The current CSV importer assigns local receipt time on import. An end-of-day upload can provide follow-up labels and support the quality report, but cannot produce same-evening decisions. Operational replay requires timestamped, timely ingestion. Never backdate a batch to make it eligible.

- The [label rule](plan.md#data-and-ground-truth) requires complete open follow-up at +5, +10 and +15 minutes and two consecutive positives for an onset. Skip windows crossing midnight. Late development labels are masked at the block boundary. Unknown follow-up still consumes an alert slot if selected. The evaluator counts such alerts separately.
- Inputs include site, local calendar, availability and state for six earlier five-minute slots, and counts of active verified events and those started within 15 minutes. Events must have occurred, become known and arrived by the cutoff. Expiry is exclusive. Target-site kinds are `incident`, `restriction`, `access_change` and `queue_report`. Benia Bagh accepts `parking`, `parking_queue` and `parking_full`. Dashashwamedh accepts `dispersal` and `ghat_dispersal`. Scheduled ceremonies and free text cannot trigger these features.
- Use the same chronological 60/10/10/20 split by observed date. The exploratory minimum is 18 dates, 10 distinct onsets and 10 negative windows in training, two of each in validation and calibration, and a complete test window. These are engineering safeguards for fitting. They do not establish statistical reliability. The evaluator reports `waiting_for_field_data` when insufficient.
- Compare least-recently-reviewed rotation, a site-hour rate smoothed with ten global-prior observations, local-only logistic regression, full logistic regression and XGBoost. Refit logistic regression with each feature group removed. Check feature coverage before interpreting an unchanged score.
- Choose a raw score threshold by episode F1 on validation deciles, breaking ties in favour of fewer alerts. Use one review per cutoff and a 15-minute cooldown per site. Rotation and cooldown reset daily. A distinct episode is keyed by site and first positive time. Report precision on verifiable alerts, recall on eligible episodes, median lead, missed episodes, unmatched alerts per 12 eligible decision slots and abstentions. Score calibrated probabilities separately on complete windows. Calibration never changes review order.
- Reports separate festival-marked test days from other days. The festival annotation is excluded from predictors. Compare recall and unmatched rates to the strongest validation baseline with paired day resampling when at least ten test days and sufficient valid resamples exist. Missing intervals are reported as null. A separate prospective event-day study is still required.

**Current status** · No field observations were available for Phase 4. In-memory tests exercise the warning path only. No warning policy has been promoted, no live traffic service was contacted and no field performance is claimed.
