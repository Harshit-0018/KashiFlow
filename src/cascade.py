"""Directional five-minute queue replay and optional exact-onset study."""

import argparse
import json
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np

from . import hawkes
from . import queue_model as q
from .models import calibrate, classifier, matrix, paired_interval, probability_metrics


def signals(records, events):
    """Build unique source onsets, keeping occurrence separate from availability."""
    log = defaultdict(list)
    for series, t in records:
        before, first, second = [
            records.get((series, t + k * q.STEP)) for k in (-1, 0, 1)
        ]
        window = (before, first, second)
        if all(r and r["access"] == "open" for r in window) and [
            r["queue_at_marker"] for r in window
        ] == ["0", "1", "1"]:
            received = max(datetime.fromisoformat(r["received_at"]) for r in window)
            log[t.date()].append((series[0], t, max(t + q.STEP, received), None))
    for e in events:
        kinds = {"ben": q.PARKING, "das": q.DISPERSAL}.get(e["site"], ())
        if e["verification"] != "verified" or e["event_kind"] not in kinds:
            continue
        start, known, received, end = (
            datetime.fromisoformat(e[k])
            for k in ("occurred_at", "known_at", "received_at", "expires_at")
        )
        log[start.date()].append((e["site"], start, max(start, received, known), end))
    return log


def active(log, t):
    # Two notices for the same source onset count once, even with different IDs.
    return {
        (source, start)
        for source, start, ready, end in log.get(t.date(), [])
        if start < t and ready <= t and (end is None or t < end)
    }


def edges(rows, log, records):
    """Training-only support, counted once per source onset and target."""
    support = defaultdict(set)
    paired = {
        (series[0], stamp): datetime.fromisoformat(obs["received_at"])
        for (series, stamp), obs in records.items()
        if obs["access"] == "open" and obs["queue_at_marker"] != "unknown"
    }
    for row in rows:
        if row["y"] is None:
            continue
        for src, start in active(log, row["t"]):
            if src in q.SITES:
                receipt = paired.get((row["site"], start))
                if receipt is None or receipt > row["t"]:
                    continue
            if src != row["site"]:
                support[src, row["site"]].add(start)
    return {
        pair: len(stamps)
        for pair, stamps in sorted(support.items())
        if len(stamps) >= 3 and len({t.date() for t in stamps}) >= 3
    }


def features(log, row, pairs, half):
    t = row["t"]
    history = active(log, t)
    return [
        sum(
            2 ** (-(t - start).total_seconds() / (60 * half))
            for s, start in history
            if s == src
        )
        if target == row["site"]
        else 0.0
        for src, target in pairs
    ]


def metric(m):
    return (
        2 * m["hits"] / max(1, m["alerts"] - m["unverifiable"] + m["episodes"]),
        -m["alerts"],
    )


def tune(rows, scores, rotation=False):
    grid = (
        [0.0]
        if rotation
        else np.unique(np.quantile(scores, np.linspace(0, 1, 11))).tolist()
    )
    curve = [dict(threshold=p, **q.policy(rows, scores, p, rotation)) for p in grid]
    return max(curve, key=metric), curve


def experiment(sets, records, events):
    train, val, cal, test = sets.values()
    train = [r for r in train if r["y"] is not None]
    cal = [r for r in cal if r["y"] is not None]
    log = signals(records, events)
    pairs = edges(train, log, records)
    if not any(src in q.SITES for src, _ in pairs):
        return dict(
            status="waiting_for_paired_onsets",
            enabled=False,
            reason="Need a road pair with known source onsets on three training dates",
        )

    def augmented(rows, half, links):
        return np.column_stack(
            [matrix(rows), np.array([features(log, r, links, half) for r in rows])]
        )

    def predictor(half, links=pairs):
        def design(rows):
            return matrix(rows) if half is None else augmented(rows, half, links)

        model = classifier("logistic").fit(design(train), [r["y"] for r in train])
        return lambda rows: model.predict_proba(design(rows))[:, 1]

    methods = {
        "rotation": lambda rows: np.ones(len(rows)),
        "site_hour": lambda rows: q.smooth(train, rows),
        "phase4": predictor(None),
    }
    controls = list(methods)
    for half in hawkes.HALVES:
        methods[half] = predictor(half)
    context = [pair for pair in pairs if pair[0] not in q.SITES]
    if context:
        for half in hawkes.HALVES:
            name = f"context_{half}"
            controls.append(name)
            methods[name] = predictor(half, context)
    tuning = {key: tune(val, fn(val), key == "rotation") for key, fn in methods.items()}

    def objective(key):
        return metric(tuning[key][0])

    best = max(hawkes.HALVES, key=objective)
    baseline = max(controls, key=objective)
    results = {}
    days = sorted({r["t"].date() for r in test})
    festival = {r["t"].date() for r in test if r["festival"]}
    for key in (*controls, best):
        fn = methods[key]
        raw = fn(test)
        threshold = tuning[key][0]["threshold"]

        def replay(subset):
            indices = [i for i, r in enumerate(test) if r["t"].date() in subset]
            return q.policy(
                [test[i] for i in indices], raw[indices], threshold, key == "rotation"
            )

        report = dict(
            threshold=threshold,
            test=replay(set(days)),
            daily={str(d): replay({d}) for d in days},
            festival=replay(festival) if festival else None,
        )
        if key != "rotation":
            probabilities = (
                raw
                if key == "site_hour"
                else calibrate(fn(cal), [r["y"] for r in cal], raw)
            )
            known = [i for i, r in enumerate(test) if r["y"] is not None]
            report["probability"] = probability_metrics(
                [test[i]["y"] for i in known], probabilities[known]
            )
        results["cascade" if key == best else key] = report

    candidate = results["cascade"]
    ref = results[baseline]
    daily = [(m, ref["daily"][d]) for d, m in candidate["daily"].items()]
    recall = paired_interval([(a["hits"] - b["hits"], a["episodes"]) for a, b in daily])
    false = paired_interval(
        [(12 * (a["unmatched"] - b["unmatched"]), a["slots"]) for a, b in daily]
    )
    f = candidate["festival"]
    festival_ok = bool(
        f
        and f["episodes"]
        and f["hits"] >= ref["festival"]["hits"]
        and f["unmatched"] <= ref["festival"]["unmatched"]
    )
    stable = bool(recall and recall[0] > 0 and false and false[1] <= 0 and festival_ok)
    return dict(
        status="retrospective_only",
        enabled=False,
        paired_training_onsets={f"{s}->{t}": n for (s, t), n in pairs.items()},
        half_life_minutes=best,
        reference=baseline,
        validation_curves={str(k): v[1] for k, v in tuning.items()},
        policies=results,
        recall_delta_ci95=recall,
        unmatched_per_hour_delta_ci95=false,
        festival_check=festival_ok,
        stable_gain=stable,
    )


def distances():
    """Physical context only, separate from fitted temporal weights."""
    network = json.loads(Path("reference/analysis.json").read_text(encoding="utf8"))[
        "network"
    ]
    return {s: row["to_m"] for s, row in network["sites"].items()}


def field(root, source):
    db_path = root / "kashi.sqlite"
    if db_path.is_file():
        db = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            discrete = q.backtest(db, source, experiment=experiment)
        finally:
            db.close()
    else:
        discrete = dict(status="waiting_for_field_data", reason="No field database")
    onsets = root / "onsets.json"
    precise = (
        hawkes.study(json.loads(onsets.read_text(encoding="utf8")))
        if onsets.is_file()
        else dict(
            status="waiting_for_precise_onsets",
            reason="No continuous sessions supplied",
            enabled=False,
        )
    )
    return dict(
        enabled=False,
        source=source,
        queue=discrete,
        hawkes=precise,
        directed_metres=distances(),
    )


def demo():
    """Use fixed simulation parameters only. Never access field or provider data."""
    cases = {}
    for days in (120, 365):
        for label, coupling in (("linked", 0.65), ("independent", 0.0)):
            report = hawkes.study(hawkes.simulate(coupling, days=days))
            cases[f"{days}-{label}"] = dict(
                injected_weight=coupling,
                injected_half_life=15 if coupling else None,
                **report,
            )
    return dict(
        source="synthetic",
        seed=42,
        enabled=False,
        cases=cases,
        directed_metres=distances(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--demo", action="store_true", help="Rebuild only the public simulated study"
    )
    parser.add_argument(
        "--source", choices=("manual", "approved_aggregate"), default="manual"
    )
    args = parser.parse_args()
    if args.demo:
        content = json.dumps(demo(), indent=2, allow_nan=False)
        Path("reference/cascade.json").write_text(content + "\n", encoding="utf8")
        page = Path("src/cascade.html").read_text(encoding="utf8")
        Path("Cascade.html").write_text(
            page.replace("__STUDY__", content), encoding="utf8"
        )
        print("Rebuilt synthetic cascade study")
    else:
        root = Path("private")
        result = field(root, args.source)
        folder = root / "export"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"cascade-{args.source}.json").write_text(
            json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
        )
        print(result["queue"]["status"], result["hawkes"]["status"])


if __name__ == "__main__":
    main()
