"""Offline queue-warning evaluation. No inference from route speeds or simulated cases."""

import argparse
import json
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta
from itertools import groupby
from pathlib import Path
from statistics import median

import numpy as np

from . import labels
from .models import (
    calendar,
    calibrate,
    classifier,
    matrix,
    paired_interval,
    partition,
    probability_metrics,
)

STEP = timedelta(minutes=5)
SITES = ("gir", "god", "mai", "son")
PARKING = {"parking", "parking_queue", "parking_full"}
DISPERSAL = {"dispersal", "ghat_dispersal"}
REPORTS = {"incident", "restriction", "access_change", "queue_report"}


def inputs(records, events, series, t):
    site = series[0]
    history = []
    for lag in range(1, 7):
        obs = records.get((series, t - STEP * lag))
        available = bool(
            obs
            and obs["received_at"] <= t.isoformat()
            and obs["access"] == "open"
            and obs["queue_at_marker"] != "unknown"
        )
        history.extend(
            [int(available and obs["queue_at_marker"] == "1"), int(available)]
        )
    active = [
        e
        for e in events
        if e["verification"] == "verified"
        and max(e["known_at"], e["received_at"], e["occurred_at"])
        <= t.isoformat()
        < e["expires_at"]
    ]

    def signals(at, kinds):
        ages = [
            (t - datetime.fromisoformat(e["occurred_at"])).total_seconds() / 60
            for e in active
            if e["site"] == at and e["event_kind"] in kinds
        ]
        return [len(ages), sum(age <= 15 for age in ages)]

    return dict(
        site=[int(site == s) for s in SITES],
        calendar=calendar(t),
        history=history,
        reports=signals(site, REPORTS),
        parking=signals("ben", PARKING),
        dispersal=signals("das", DISPERSAL),
    )


def examples(records, events):
    """Unknown future outcomes remain in the decision pool and consume capacity."""
    for (series, t), outcome in zip(
        sorted(records), labels.outcomes(records), strict=True
    ):
        if (
            outcome["new_queue_15m"] == "ineligible"
            or outcome["received_at"] > t.isoformat()
        ):
            continue
        if (t + 3 * STEP).date() != t.date():
            continue
        label = outcome["new_queue_15m"]
        y = None if label == "unknown" else int(label)
        episode = None
        ready = None
        if y is not None:
            future = [records[series, t + i * STEP] for i in (1, 2, 3)]
            ready = max(r["received_at"] for r in future)
            if y:
                start = 1 if all(r["queue_at_marker"] == "1" for r in future[:2]) else 2
                episode = (series[0], t + start * STEP)
        yield dict(
            t=t,
            site=series[0],
            x=inputs(records, events, series, t),
            y=y,
            episode=episode,
            ready=ready,
            festival=outcome["context"] == "festival",
        )


def policy(rows, scores, threshold, rotation=False):
    """Select one site per decision time before examining its label."""
    by_time = groupby(zip(rows, scores, strict=True), key=lambda item: item[0]["t"])
    episodes = {r["episode"] for r in rows if r["episode"]}
    matched = set()
    last = {}
    leads = []
    alerts = unknown = slots = 0
    day = None
    for t, group in by_time:
        if day != t.date():
            last.clear()
            day = t.date()
        slots += 1
        options = [
            (r, p)
            for r, p in group
            if p >= threshold
            and (r["site"] not in last or t - last[r["site"]] >= 3 * STEP)
        ]
        if not options:
            continue
        if rotation:
            r = sorted(
                options,
                key=lambda pair: (
                    last.get(pair[0]["site"], datetime.min.replace(tzinfo=t.tzinfo)),
                    pair[0]["site"],
                ),
            )[0][0]
        else:
            r = min(options, key=lambda pair: (-pair[1], pair[0]["site"]))[0]
        last[r["site"]] = t
        alerts += 1
        if r["y"] is None:
            unknown += 1
        elif r["episode"] and r["episode"] not in matched:
            matched.add(r["episode"])
            leads.append((r["episode"][1] - t).total_seconds() / 60)
    hits = len(matched)
    false = alerts - unknown - hits
    return dict(
        slots=slots,
        alerts=alerts,
        unverifiable=unknown,
        episodes=len(episodes),
        hits=hits,
        missed=len(episodes) - hits,
        unmatched=false,
        recall=round(hits / len(episodes), 4) if episodes else None,
        precision=round(hits / (alerts - unknown), 4) if alerts > unknown else None,
        median_lead_min=median(leads) if leads else None,
        unmatched_per_hour=round(false * 12 / slots, 4) if slots else None,
        abstention=round(1 - alerts / slots, 4) if slots else None,
    )


def smooth(train, rows):
    prior = np.mean([r["y"] for r in train])
    groups = defaultdict(list)
    for r in train:
        groups[r["site"], r["t"].hour].append(r["y"])

    def rate(r):
        labels = groups[r["site"], r["t"].hour]
        return (sum(labels) + 10 * prior) / (len(labels) + 10)

    return np.array([rate(r) for r in rows])


def evaluate(sets):
    train, val, cal, test = sets.values()
    train = [r for r in train if r["y"] is not None]
    cal = [r for r in cal if r["y"] is not None]
    known = [i for i, r in enumerate(test) if r["y"] is not None]
    targets = [test[i]["y"] for i in known]
    event_days = {r["t"].date() for r in test if r["festival"]}

    def utility(m):
        return (
            2 * m["hits"] / max(1, m["alerts"] - m["unverifiable"] + m["episodes"]),
            -m["alerts"],
        )

    def compare(name, omit=()):
        if name == "rotation":
            a, b = np.ones(len(val)), np.ones(len(test))
        elif name == "site_hour":
            a, b = smooth(train, val), smooth(train, test)
        else:
            model = classifier(name).fit(matrix(train, omit), [r["y"] for r in train])

            def predict(rows):
                return model.predict_proba(matrix(rows, omit))[:, 1]

            a, b = predict(val), predict(test)
        # Select the validation F1 operating point on raw ranks. Never inspect test outcomes here.
        grid = (
            [0.0]
            if name == "rotation"
            else np.unique(np.quantile(a, np.arange(0, 1.01, 0.1))).tolist()
        )
        curve = [
            dict(threshold=p, **policy(val, a, p, name == "rotation")) for p in grid
        ]

        choice = max(curve, key=utility)["threshold"]
        result = dict(
            validation_curve=curve,
            threshold=choice,
            test=policy(test, b, choice, name == "rotation"),
        )
        result["daily"] = {}
        for d, group in groupby(zip(test, b), key=lambda pair: pair[0]["t"].date()):
            items, values = zip(*group)
            result["daily"][str(d)] = policy(items, values, choice, name == "rotation")
        for label, flag in (("festival_days", True), ("other_days", False)):
            selected = [
                i for i, r in enumerate(test) if (r["t"].date() in event_days) == flag
            ]
            if selected:
                result[label] = policy(
                    [test[i] for i in selected], b[selected], choice, name == "rotation"
                )
        if name != "rotation":
            if name != "site_hour":
                b = calibrate(predict(cal), [r["y"] for r in cal], b)
            result["probability"] = probability_metrics(targets, b[known])
        return result

    scores = {
        name: compare(name) for name in ("rotation", "site_hour", "logistic", "xgboost")
    }
    scores["local_only"] = compare("logistic", ("reports", "parking", "dispersal"))
    for group in train[0]["x"]:
        scores["without_" + group] = compare("logistic", [group])
    reference = max(
        ("rotation", "site_hour", "local_only"),
        key=lambda k: max(map(utility, scores[k]["validation_curve"])),
    )
    for name in ("logistic", "xgboost"):
        comparisons = [
            (m, scores[reference]["daily"][d]) for d, m in scores[name]["daily"].items()
        ]
        scores[name]["comparison"] = dict(
            reference=reference,
            recall_delta_ci95=paired_interval(
                [(a["hits"] - b["hits"], a["episodes"]) for a, b in comparisons]
            ),
            unmatched_per_hour_delta_ci95=paired_interval(
                [
                    (12 * (a["unmatched"] - b["unmatched"]), a["slots"])
                    for a, b in comparisons
                ]
            ),
        )
    return scores


def backtest(db, source="manual", *, experiment=None):
    if source not in ("manual", "approved_aggregate"):
        raise ValueError("Choose a field source")
    db.row_factory = sqlite3.Row
    records = {}
    registry = {}
    for row in db.execute("SELECT * FROM observations WHERE source_kind=?", (source,)):
        key = tuple(
            row[k] for k in ("site", "approach", "marker_version", "source_kind")
        )
        if registry.setdefault(key[0], key) != key:
            raise ValueError(
                "Use a separate database for changed markers or approaches at one site"
            )
        records[key, datetime.fromisoformat(row["observed_at"])] = dict(row)
    events = list(db.execute("SELECT * FROM events WHERE verification='verified'"))
    rows = sorted(examples(records, events), key=lambda r: (r["t"], r["site"]))
    dates = {t.date() for _, t in records}
    result = dict(
        status="waiting_for_field_data",
        source=source,
        observations=len(records),
        dates=len(dates),
        timely_candidates=len(rows),
        late_readings=sum(
            r["received_at"] > t.isoformat() for (_, t), r in records.items()
        ),
    )
    if len(dates) < 18:
        return dict(result, reason="Need at least 18 observed dates")
    blocks = partition(dates)
    sets = {}
    for k, days in blocks.items():
        end = (days[-1] + timedelta(days=1)).isoformat()
        block = []
        for r in rows:
            if r["t"].date() in days:
                # Labels arriving after a development block cannot influence fitting or tuning.
                if k != "test" and r["ready"] and r["ready"] >= end:
                    r = dict(r, y=None, episode=None)
                block.append(r)
        sets[k] = block
    result["blocks"] = {
        k: dict(
            first=str(blocks[k][0]),
            last=str(blocks[k][-1]),
            positives=sum(r["y"] == 1 for r in items),
            negatives=sum(r["y"] == 0 for r in items),
            unknown=sum(r["y"] is None for r in items),
            episodes=len({r["episode"] for r in items if r["episode"]}),
        )
        for k, items in sets.items()
    }
    for k in ("train", "validation", "calibration"):
        stats = result["blocks"][k]
        needed = 10 if k == "train" else 2
        if min(stats["episodes"], stats["negatives"]) < needed:
            return dict(
                result, reason=f"Need {needed} distinct episodes and negatives in {k}"
            )
    if not any(r["y"] is not None for r in sets["test"]):
        return dict(result, reason="Need a complete test outcome")
    if experiment is not None:
        result.update(experiment(sets, records, events))
        return result
    result.update(
        status="exploratory_replay",
        policies=evaluate(sets),
        feature_coverage={
            group: sum(r["x"][group][0] > 0 for r in rows)
            for group in ("reports", "parking", "dispersal")
        },
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", choices=("manual", "approved_aggregate"), default="manual"
    )
    args = parser.parse_args()
    root = Path("private")
    path = root / "kashi.sqlite"
    if not path.exists():
        raise SystemExit("Run python -m src.collect init first")
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        report = backtest(db, args.source)
    finally:
        db.close()
    out = root / "export"
    out.mkdir(exist_ok=True)
    (out / f"queue-{args.source}.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    print(report["status"], report.get("reason", "See private report"))


if __name__ == "__main__":
    main()
