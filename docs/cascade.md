# Phase 5 · Can one queue help predict another?

The field question is whether monitoring **Girjaghar** helps a reviewer catch a new sustained queue at **Godowlia** before it reaches a marker. The reverse direction gets a separate estimate. Both places can be busy at the same time even when neither one influences the other.

[Open the offline experiment](../Cascade.html) · [Inspect simulation results](../reference/cascade.json) · [Review the field protocol](plan.md)

## Try the study

Download the raw HTML and open it locally. Swap the direction, move the time slider and switch between 120 and 365 simulated days. Select **Shared rush hour only** to check what happens when there is no link. Street distances come from the [Phase 3 directed network](analysis.md), © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. These distances provide geographic context only. An apparent lead at a road cannot identify the path vehicles followed.

With the [Phase 4 environment](forecast.md#run-locally) installed, run these commands from the repository root.

```sh
python -m src.cascade --demo
python -m src.cascade
python -m src.cascade --source approved_aggregate
```

Only the first command generates public files. It uses a fixed seed and reads the published road distances. The others read local data and write separate reports under `private/export/cascade-<source>.json`. The source option selects the five-minute stream. The optional continuous study uses its own file independently. Every report keeps live alerts disabled. No command needs a network or API key.

## What the simulation found

Each evening has three hours of exposure. The two simulated roads have independent background rates of 1.7, 4.2 and 2.1 arrivals per hour. In the linked case each Girjaghar onset additionally produces an average of 0.65 direct Godowlia events over an unlimited horizon, with a 15-minute half-life. Events after the observation window are discarded. The control shares the hourly pattern and has no cross-road effects.

| Simulation | Fitted Girjaghar → Godowlia weight | Selected half-life | Daily gain vs hourly pattern | Daily gain vs same-road model | Reliable gain in this run |
|---|---:|---:|---:|---:|---|
| Linked, 120 days | 0.750 | 15 min | +0.251 | +0.164 | No |
| Independent, 120 days | 0.085 | 5 min | −0.010 | −0.010 | No |
| Linked, 365 days | 0.878 | 30 min | +0.604 | +0.610 | Yes |
| Independent, 365 days | 0.015 | 30 min | −0.004 | −0.004 | No |

The linked 365-day run recovered the direction and overestimated both the strength and duration. Its 73 held-out days included 1,555 onsets. The 95% intervals for mean daily log-likelihood gain were 0.411–0.823 against the hourly pattern and 0.446–0.789 against the same-road model. Higher log likelihood means the event times were better explained after accounting for quiet time.

These runs share a seed and the shorter simulations are prefixes of the longer ones. They check software behavior under known conditions. They cannot establish a required number of days, identify a causal traffic link or measure accuracy in Varanasi.

## Five-minute field replay

[The evaluator](../src/cascade.py) follows the [Phase 4 receipt-time and split rules](forecast.md#field-evaluation). Use the existing observations and verified event tables. A delayed batch import cannot recreate a timely decision. Do not change receipt times.

1. Count one onset for a clear reading followed by two consecutive positive readings at the same open marker. Its time is the first positive. It becomes usable after the confirming reading and all required receipts. Continuing queues add no new onsets. A verified parking or dispersal report also needs a start before the decision, a known time and receipt by the cutoff, and an unexpired notice. Deduplicate by source and onset time.
2. Consider directed pairs only with qualifying source onsets on at least three training dates. For roads, the target must also have an open, known reading at the source onset available by the training decision. Without any supported road pair, return `waiting_for_paired_onsets`.
3. At a decision, sum **2^(−age in minutes / half-life)** for known same-day onsets from each source, separately by target. A single onset contributes 0.5 after one half-life. Learn directional weights with regularised logistic regression on top of the Phase 4 features. These features summarize past activity and never supply future labels.
4. Select among 5, 15 and 30 minutes and choose the review threshold by validation episode F1. Compare with rotation, smoothed site-hour rates, Phase 4 logistic regression and, when available, models adding only the decaying context signals. Calibrate probability estimates separately. Keep the one-review limit, 15-minute site cooldown and one match per eligible episode.
5. Require a positive lower bound for the paired recall difference and a nonpositive upper bound for the difference in unmatched alerts per monitored hour. Also require festival evidence with no deterioration in hits or unmatched alerts. With fewer than ten test dates the interval is unavailable. Even passing these checks only qualifies a model for further study.

## Continuous event-time study

The [Hawkes estimator](../src/hawkes.py) requires a separate verified stream with actual onset times and uninterrupted coverage of all included sites. Store it only in `private/onsets.json`. This format example includes a quiet session and is too small to fit.

```json
{
  "clock": "Asia/Kolkata",
  "resolution": "onset_seconds",
  "sites": ["gir", "god"],
  "sessions": [
    {"day":"2000-01-01","start_hour":17,"end_hour":20,"continuous":true,"onsets":[[95,"gir"],[624,"god"]]},
    {"day":"2000-01-02","start_hour":17,"end_hour":20,"continuous":true,"onsets":[]}
  ]
}
```

The first element of each onset is integer seconds since the session started. The end is exclusive. Use one session per observed date, stable definitions at every road and complete event logs including quiet periods. Exclude interruptions and retain an audit of exclusions. Never convert five-minute samples, scheduled festivities or route speeds into precise timestamps. The loader rejects duplicate site times, invalid hours, out-of-window times and wholly five-minute-aligned training streams. Independent verification of provenance is still required.

- Use at least 50 monitored dates and 30 training onsets per site. Split 60/20/20 chronologically. The gain check also requires at least five onsets per site in each evaluation block. These are exploratory fitting safeguards.
- Fit one background rate per target and clock hour. Earlier source events add **weight × β × exp(−β × age)** to the rate per minute, with β = ln(2) / half-life. The fitted matrix stores sources in rows and targets in columns. Simultaneous events see the same prior history. Each session restarts with no history.
- Maximise the event log rates minus their exact integrated intensity over all monitored time. Each source contributes **weight × (1 − exp(−β × remaining minutes))** to that integral. Nonnegative incoming weights sum to at most 0.95 per target, bounding the spectral radius below one.
- Compare an hourly Poisson process, a same-road Hawkes process and the full network. Select half-lives for each Hawkes model independently on validation dates. Keep parameters fixed on test dates, updating history only from earlier onsets. This is a retrospective event-time likelihood study assuming immediate observation.
- Resample paired held-out dates 2,000 times. Both lower 95% bounds must exceed zero for a stable gain. Unobserved common causes, changes in recording practices and dependencies between days can still distort the result.

**Field status** · No verified paired marker series or continuous onset logs were available. TomTom verification remains on hold. Road speed alone cannot supply either type of ground truth.
