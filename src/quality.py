"""Summarize fresh observations in a private local report. No network calls."""

import json
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from . import labels


def field_quality(db):
    series = defaultdict(dict)
    for row in db.execute("SELECT * FROM observations ORDER BY observed_at"):
        key = (row[7], row[1], row[2], row[3])
        series[key][datetime.fromisoformat(row[0])] = dict(zip(labels.FIELDS, row))
    reports = []
    times = defaultdict(lambda: defaultdict(set))
    for key, observations in series.items():
        source, site, approach, marker = key
        records = {(key, ts): v for ts, v in observations.items()}
        results = list(labels.outcomes(records))
        counts = Counter(r["new_queue_15m"] for r in results)
        by_day = defaultdict(list)
        episodes = 0
        step = timedelta(minutes=5)
        for ts, obs in observations.items():
            by_day[ts.date()].append(ts)
            if obs["access"] == "open" and obs["queue_at_marker"] != "unknown":
                times[source][site].add(ts)

            def known(t, v, observations=observations):
                r = observations.get(t)
                return r and r["access"] == "open" and r["queue_at_marker"] == v

            if known(ts - step, "0") and known(ts, "1") and known(ts + step, "1"):
                episodes += 1
        expected = sum(1 + (max(v) - min(v)) // step for v in by_day.values())
        reports.append(
            {
                "source": source,
                "site": site,
                "approach": approach,
                "marker": marker,
                "days": len(by_day),
                "records": len(observations),
                "last": max(observations).isoformat(),
                "empty_slots_inside_daily_span": expected - len(observations),
                "labels": dict(counts),
                "observed_onsets": episodes,
            }
        )
    return {
        "series": reports,
        "paired_open_slots": {
            source: len(t["gir"] & t["god"]) for source, t in times.items()
        },
    }


def report(root):
    result = {
        "field": {"series": [], "paired_open_slots": {}},
        "flow": {"attempts": {}, "retained": 0},
    }
    for key, name in [("field", "kashi.sqlite"), ("flow", "flow.sqlite")]:
        path = root / name
        if path.is_file():
            db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            try:
                if key == "field":
                    result[key] = field_quality(db)
                else:
                    result[key]["attempts"] = dict(
                        db.execute(
                            "SELECT status,count(*) FROM attempts GROUP BY status"
                        )
                    )
                    result[key]["retained"] = db.execute(
                        "SELECT count(*) FROM readings"
                    ).fetchone()[0]
                    result[key]["quality"] = dict(
                        db.execute(
                            "SELECT quality,count(*) FROM readings GROUP BY quality"
                        )
                    )
            finally:
                db.close()
    return result


if __name__ == "__main__":
    root = Path("private")
    summary = json.dumps(report(root), indent=2)
    (root / "export").mkdir(exist_ok=True, parents=True)
    (root / "export/coverage.json").write_text(summary + "\n", encoding="utf8")
    print(summary)
