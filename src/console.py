"""Public dashboard data and an isolated synthetic evening. No field or live access."""

import json
from datetime import datetime, timedelta
from pathlib import Path

from .labels import outcomes

ROOT = Path(__file__).resolve().parents[1]
VERSION = "evening-v1"
SITES = ("god", "gir", "mai", "son")
BASE = (23, 29, 20, 18)
TIMES = tuple(f"18:{m:02d}" for m in range(0, 45, 5))
# Clock minutes relative to 18:00. Illustrative effects from the original scenario demo.
EVENTS = (
    (0, 30, "das", "Ghat dispersal", (38, 18, 4, 12)),
    (10, 30, "ben", "Parking queue", (11, 36, 7, 2)),
    (25, 35, "mai", "Access restriction", (17, 14, 39, 5)),
)
# Asset for scoring only. The selector sees the current row and available reports.
TRACES = {
    "god": "001100000000",
    "gir": "000011000000",
    "mai": "000000000011",
    "son": "000000110000",
}
LIMIT = 32


def read(name):
    return json.loads(
        (ROOT / "reference" / (name + ".json")).read_text(encoding="utf8")
    )


def overview():
    geo = json.loads((ROOT / "data/sites.geojson").read_text(encoding="utf8"))
    places = {
        f["properties"]["id"]: dict(
            name=f["properties"]["name"], xy=f["geometry"]["coordinates"]
        )
        for f in geo["features"]
    }
    return dict(
        places=places,
        roads=SITES,
        analysis=read("analysis"),
        streets=read("streets"),
        forecast=read("forecast"),
        dates=list(read("replay")),
        times=TIMES,
        archive=read("archive"),
        live=False,
    )


def state(minute):
    reports = [
        dict(
            site=site,
            title=title,
            age=minute - start,
            expires_in=end - minute,
            weights=weights,
        )
        for start, end, site, title, weights in EVENTS
        if start <= minute < end
    ]
    readings = {
        site: dict(
            queue=int(TRACES[site][minute // 5]),
            access="restricted" if any(e["site"] == site for e in reports) else "open",
        )
        for site in SITES
    }
    return dict(
        at=f"18:{minute:02d}",
        source="synthetic",
        observations=readings,
        reports=reports,
    )


def choose(frame, last):
    minute = int(frame["at"][-2:])
    ranking = []
    for i, site in enumerate(SITES):
        obs = frame["observations"][site]
        cooldown = max(0, last.get(site, -15) + 15 - minute)
        reason = None
        if obs["access"] != "open":
            reason = "Restricted access"
        elif obs["queue"]:
            reason = "Already queued"
        elif cooldown:
            reason = f"Cooldown · {cooldown} min left"
        effects = [
            dict(
                reason=e["title"],
                age=e["age"],
                lift=round(e["weights"][i] * 2 ** (-e["age"] / 15), 2),
            )
            for e in frame["reports"]
        ]
        ranking.append(
            dict(
                site=site,
                base=BASE[i],
                effects=effects,
                score=round(BASE[i] + sum(e["lift"] for e in effects), 2),
                excluded=reason,
            )
        )
    ranking.sort(key=lambda r: (bool(r["excluded"]), -r["score"], r["site"]))
    top = ranking[0]
    pick = top["site"] if not top["excluded"] and top["score"] >= LIMIT else None
    abstention = (
        None
        if pick
        else (
            "No eligible approach"
            if top["excluded"]
            else "All eligible scores below threshold"
        )
    )
    return dict(
        decision_id=f"{VERSION}-{minute:02d}",
        at=frame["at"],
        source="synthetic",
        policy=VERSION,
        threshold=LIMIT,
        ranking=ranking,
        pick=pick,
        abstention=abstention,
    )


def decisions():
    last = {}
    result = {}
    for at in TIMES:
        minute = int(at[-2:])
        item = choose(state(minute), last)
        if item["pick"]:
            last[item["pick"]] = minute
        result[at] = item
    return result


def reveal(decision):
    minute = int(decision["at"][-2:])
    frames = [state(minute + offset) for offset in (0, 5, 10, 15)]
    outcomes_by_site = {}
    for site in SITES:
        series = (site, "inbound", "v1", "synthetic")
        entries = {}
        for i, f in enumerate(frames):
            obs = f["observations"][site]
            entries[
                series, datetime(2000, 1, 1, 18, minute) + timedelta(minutes=5 * i)
            ] = dict(access=obs["access"], queue_at_marker=str(obs["queue"]))
        outcomes_by_site[site] = next(outcomes(entries))["new_queue_15m"]
    pick = decision["pick"]
    caught = outcomes_by_site.get(pick)
    missed = [s for s, v in outcomes_by_site.items() if v == "1" and s != pick]
    result = (
        "Hit"
        if caught == "1"
        else "Unverifiable"
        if caught == "unknown"
        else "Miss"
        if missed
        else "False alert"
        if pick
        else "No alert"
    )
    return dict(
        result=result,
        missed=missed,
        labels=outcomes_by_site,
        frames=[dict(at=f["at"], observations=f["observations"]) for f in frames[1:]],
    )


def snapshot():
    """Only these public resources are embedded in the portable app."""
    picks = decisions()
    return dict(
        overview=overview(),
        forecast=read("replay"),
        cascade=read("cascade"),
        replay={t: state(int(t[-2:])) for t in TIMES},
        watch=picks,
        outcome={t: reveal(p) for t, p in picks.items()},
    )


if __name__ == "__main__":
    print(json.dumps(snapshot(), separators=(",", ":"), allow_nan=False))
