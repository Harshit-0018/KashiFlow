"""Backtest next-quarter citywide route-time premiums on the 2019 archive."""

import argparse
import csv
import gzip
import json
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .models import (
    calendar,
    calibrate,
    classifier,
    matrix,
    paired_interval,
    partition,
    probability_metrics,
    regressor,
)

TABLE = Path("reference/city_quarter.csv")
STEP = timedelta(minutes=15)
HIGH = 30


def aggregate(source, output):
    totals = defaultdict(lambda: [0, 0, 0, 0])
    with gzip.open(source, "rt", encoding="utf8") as f:
        for row in csv.DictReader(f):
            slot = int(row["querytime_min"]) // 15
            a = totals[row["day"], slot]
            a[0] += 1
            for i, k in enumerate(("dist_m", "traffic_s", "notraffic_s"), 1):
                a[i] += int(float(row[k]))
    with output.open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow("day slot queries distance_m traffic_s no_traffic_s".split())
        for key, values in sorted(totals.items()):
            w.writerow([*key, *values])


def read(path=TABLE):
    buckets = {}
    check = defaultdict(lambda: np.zeros(4, dtype=int))
    with path.open(encoding="utf8") as f:
        for r in csv.DictReader(f):
            slot = int(r["slot"])
            t = datetime.fromisoformat(r["day"]) + slot * STEP
            values = [
                int(r[k])
                for k in ("queries", "distance_m", "traffic_s", "no_traffic_s")
            ]
            if not 0 <= slot < 96 or min(values) <= 0 or t in buckets:
                raise ValueError("Invalid or repeated quarter")
            n, d, s, base = values
            buckets[t] = (100 * (s / base - 1), n, 3.6 * d / s)
            check[r["day"], slot // 4] += values
    with Path("reference/city_hour.csv").open() as f:
        hourly = {
            (day, int(hour)): list(map(int, values))
            for day, hour, *values in list(csv.reader(f))[1:]
        }
    if hourly != {k: v.tolist() for k, v in check.items()}:
        raise ValueError("Quarter totals differ from the Phase 3 hourly archive")
    return buckets


def features(buckets, t):
    """At the start of slot t, only closed intervals can supply measurements."""
    if t - STEP not in buckets:
        return None

    def lag(i):
        b = buckets.get(t - i * STEP)
        return [*b, 1] if b else [0, 0, 0, 0]

    return dict(
        calendar=calendar(t),
        recent=sum((lag(i) for i in range(1, 5)), []),
        seasonal=lag(96) + lag(672),
    )


def losses(y, p):
    diff = y - p
    return dict(
        mae=round(float(np.mean(abs(diff))), 4),
        rmse=round(float(np.sqrt(np.mean(diff**2))), 4),
    )


def fit_regressions(train):
    y = np.array([r["y"] for r in train])
    prior = defaultdict(list)
    for r in train:
        prior[r["t"].hour].append(r["y"])

    medians = {h: np.median(values) for h, values in prior.items()}
    rates = {h: np.mean(np.array(values) >= HIGH) for h, values in prior.items()}

    def hour(rows, high=False):
        return np.array(
            [rates[r["t"].hour] if high else medians[r["t"].hour] for r in rows]
        )

    def persistence(rows):
        return np.array([r["x"]["recent"][0] for r in rows])

    regressions = {"hour": hour, "persistence": persistence}
    ridge = make_pipeline(StandardScaler(), Ridge(alpha=10))
    for k, model in (
        ("ridge", ridge),
        ("xgboost", regressor()),
    ):
        model.fit(matrix(train), y)
        regressions[k] = lambda rows, m=model: m.predict(matrix(rows)).astype(float)
    scale, linear = ridge.steps[0][1], ridge.steps[1][1]
    weights = linear.coef_ / scale.scale_
    artifact = dict(
        schema="calendar-recent-seasonal-v1",
        intercept=round(float(linear.intercept_ - weights @ scale.mean_), 10),
        weights=weights.round(10).tolist(),
    )
    return regressions, artifact


def rolling(train, dates):
    """Three expanding-origin checks inside training only."""
    checks = []
    for offset in (21, 14, 7):
        start = dates[-offset]
        end = dates[len(dates) - offset + 6]
        past = [r for r in train if r["t"].date() < start]
        holdout = [r for r in train if start <= r["t"].date() <= end]
        y = np.array([r["y"] for r in holdout])
        models, _ = fit_regressions(past)
        checks.append(
            dict(
                first=str(start),
                last=str(end),
                windows=len(holdout),
                mae={k: losses(y, fn(holdout))["mae"] for k, fn in models.items()},
            )
        )
    return checks


def run(buckets):
    splits = partition(t.date() for t in buckets)
    sets = {key: [] for key in splits}
    by_date = {d: k for k, days in splits.items() for d in days}
    for t in sorted(buckets):
        x = features(buckets, t)
        if x is not None:
            sets[by_date[t.date()]].append(dict(t=t, x=x, y=buckets[t][0]))
    train, val, cal, test = sets.values()
    y, v, c, z = (np.array([r["y"] for r in rows]) for rows in sets.values())
    summary = {
        k: dict(
            first=str(d[0]),
            last=str(d[-1]),
            days=len(d),
            windows=len(sets[k]),
            high=sum(r["y"] >= HIGH for r in sets[k]),
        )
        for k, d in splits.items()
    }
    regressions, artifact = fit_regressions(train)
    validation = {k: losses(v, fn(val)) for k, fn in regressions.items()}
    winner = min(validation, key=lambda k: validation[k]["mae"])
    base = min(("hour", "persistence"), key=lambda k: validation[k]["mae"])
    residual = np.sort(abs(c - regressions[winner](cal)))
    width = float(residual[min(len(c) - 1, int(np.ceil(0.9 * (len(c) + 1))) - 1)])
    preds = {k: fn(test) for k, fn in regressions.items()}
    errors = abs(z - preds[winner])
    daily = defaultdict(list)
    for row, diff in zip(test, errors - abs(z - preds[base])):
        daily[row["t"].date()].append(diff)
    ablations = {}
    for group in train[0]["x"]:
        reduced = regressor().fit(matrix(train, [group]), y)
        ablations[group] = losses(z, reduced.predict(matrix(test, [group])))
    risks = {"hour": regressions["hour"](test, True)}
    for name in ("logistic", "xgboost"):
        clf = classifier(name).fit(matrix(train), y >= HIGH)
        risks[name] = calibrate(
            clf.predict_proba(matrix(cal))[:, 1],
            c >= HIGH,
            clf.predict_proba(matrix(test))[:, 1],
        )
    report = dict(
        target="Citywide extra travel time (%) in the next 15-minute bucket",
        quarters=len(buckets),
        queries=sum(b[1] for b in buckets.values()),
        blocks=summary,
        ridge=artifact,
        training_checks=rolling(train, splits["train"]),
        validation=validation,
        selected=winner,
        reference=base,
        test={k: losses(z, p) for k, p in preds.items()},
        mae_difference_ci95=paired_interval(
            [(sum(arr), len(arr)) for arr in daily.values()]
        ),
        interval90=dict(
            half_width_pp=round(width, 4),
            test_coverage=round(float(np.mean(errors <= width)), 5),
        ),
        xgboost_without=ablations,
        high_threshold_pct=HIGH,
        high_delay={k: probability_metrics(z >= HIGH, p) for k, p in risks.items()},
    )
    replay = defaultdict(list)
    for i, r in enumerate(test):
        t = r["t"]
        replay[str(t.date())].append(
            [
                t.hour * 4 + t.minute // 15,
                round(float(z[i]), 2),
                round(float(preds[winner][i]), 2),
                round(float(preds[base][i]), 2),
                buckets[t][1],
                round(float(risks["logistic"][i]), 4),
                round(float(risks["xgboost"][i]), 4),
            ]
        )
    return report, replay


def replay_ridge(report, buckets, t):
    test = report["blocks"]["test"]
    if (
        t.tzinfo
        or t.minute % 15
        or t.second
        or t.microsecond
        or not test["first"] <= str(t.date()) <= test["last"]
    ):
        raise ValueError(
            "Choose an IST quarter boundary inside the historical test period"
        )
    model = report["ridge"]
    if model["schema"] != "calendar-recent-seasonal-v1":
        raise ValueError("Unsupported model version")
    x = features(buckets, t)
    if x is None:
        raise ValueError("No preceding quarter available")
    terms = {}
    offset = 0
    for group, values in x.items():
        terms[group] = float(
            np.dot(values, model["weights"][offset : offset + len(values)])
        )
        offset += len(values)
    return dict(
        start_ist=t.isoformat(),
        ridge_pct=round(model["intercept"] + sum(terms.values()), 4),
        intercept=model["intercept"],
        contributions_pp=terms,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--at",
        help="Replay frozen Ridge weights at a historical IST quarter, e.g. 2019-10-05T18:00",
    )
    mode.add_argument(
        "--aggregate",
        action="store_true",
        help="Rebuild quarters from the local Phase 2 archive",
    )
    args = parser.parse_args()
    if args.at:
        try:
            report = json.loads(
                Path("reference/forecast.json").read_text(encoding="utf8")
            )
            print(
                json.dumps(
                    replay_ridge(report, read(), datetime.fromisoformat(args.at)),
                    indent=2,
                )
            )
        except ValueError as error:
            parser.error(str(error))
        return
    if args.aggregate:
        aggregate(Path("private/archive/queries.csv.gz"), TABLE)
    report, replay = run(read())
    content = json.dumps(report, indent=2, allow_nan=False)
    Path("reference/forecast.json").write_text(content + "\n", encoding="utf8")
    Path("reference/replay.json").write_text(
        json.dumps(replay, separators=(",", ":"), allow_nan=False) + "\n",
        encoding="utf8",
    )
    template = Path("src/forecast.html").read_text(encoding="utf8")
    Path("Forecast.html").write_text(
        template.replace("__REPORT__", content).replace(
            "__REPLAY__", json.dumps(replay, separators=(",", ":"))
        ),
        encoding="utf8",
    )
    print(content)


if __name__ == "__main__":
    main()
