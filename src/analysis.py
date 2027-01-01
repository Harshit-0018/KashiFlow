"""Build an offline Varanasi traffic atlas. Only public aggregate inputs are read."""

import csv
import json
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from .network import PILOT, STREETS, analyze

FIELDS = ["queries", "distance_m", "traffic_s", "no_traffic_s"]


def read(name):
    with Path("reference", name + ".csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    keys = set()
    for row in rows:
        for k in FIELDS + ["hour"]:
            row[k] = int(row[k])
        key = (row.get("day", row.get("site")), row["hour"])
        if key in keys or not 0 <= row["hour"] < 24 or min(row[k] for k in FIELDS) <= 0:
            raise ValueError("Duplicate or invalid hourly aggregate")
        keys.add(key)
    return rows


def stats(rows):
    if not rows:
        return None
    n, d, t, ref = [sum(r[k] for r in rows) for k in FIELDS]
    return {
        "n": n,
        "speed": round(3.6 * d / t, 2),
        "excess": round(100 * (t / ref - 1), 2),
    }


def profile(rows, key):
    buckets = defaultdict(list)
    for r in rows:
        buckets[key(r), r["hour"]].append(r)
    return {
        s: [stats(buckets[s, h]) for h in range(24)]
        for s in sorted({key(r) for r in rows})
    }


def backtest(rows):
    """One hour ahead, archive only. Split by date, skip missing previous hours."""
    days = sorted({r["day"] for r in rows})
    split = days[int(len(days) * 0.8)]
    past = [r for r in rows if r["day"] < split]
    global_rate = stats(past)["excess"]
    hour = profile(past, lambda r: "all")["all"]
    actual = {
        datetime.fromisoformat(r["day"]) + timedelta(hours=r["hour"]): stats([r])[
            "excess"
        ]
        for r in rows
    }
    errors = defaultdict(list)
    for d, y in sorted(actual.items()):
        lag = d - timedelta(hours=1)
        if d.date().isoformat() < split or lag not in actual or not hour[d.hour]:
            continue
        for k, p in (
            ("train_mean", global_rate),
            ("hour_of_day", hour[d.hour]["excess"]),
            ("previous_hour", actual[lag]),
        ):
            errors[k].append(abs(p - y))
    if not errors:
        raise ValueError("No eligible test hours")
    return {
        "test_start": split,
        "test_days": sum(d >= split for d in days),
        "eligible": len(errors["hour_of_day"]),
        "mae_pp": {k: round(statistics.mean(v), 2) for k, v in errors.items()},
    }


def summarize(data):
    city = read("city_hour")
    site = read("site_hour")
    bysite = profile(site, lambda r: r["site"])
    daily = profile(city, lambda r: date.fromisoformat(r["day"]).weekday())
    hours = profile(city, lambda r: "all")["all"]
    ranks = []
    for h in range(24):
        usable = [s for s in PILOT if bysite[s][h] and bysite[s][h]["n"] >= 30]
        ranks.append(sorted(usable, key=lambda s: (-bysite[s][h]["excess"], s)))
    return {
        "network": analyze(data),
        "sites": bysite,
        "weekday": daily,
        "hours": hours,
        "rankings": ranks,
        "baseline": backtest(city),
        "overall": stats(city),
    }


def build():
    data = json.loads(STREETS.read_text(encoding="utf8"))
    result = summarize(data)
    Path("reference/analysis.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    points = json.loads(Path("data/sites.geojson").read_text(encoding="utf8"))[
        "features"
    ]
    labels = {
        p["properties"]["id"]: [p["properties"]["name"], *p["geometry"]["coordinates"]]
        for p in points
    }
    # Only numbers and local labels are embedded, never private databases or credentials.
    drawing = [
        [major, [round(v / 500) for node in path for v in data["nodes"][node]]]
        for _, _, major, path in data["ways"]
    ]
    model = json.dumps([result, labels, drawing], separators=(",", ":")).replace(
        "<", "\\u003c"
    )
    template = Path("src/atlas.html").read_text(encoding="utf8")
    Path("Traffic.html").write_text(
        template.replace("{{PAYLOAD}}", model), encoding="utf8"
    )
    print(result["baseline"])


if __name__ == "__main__":
    build()
