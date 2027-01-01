"""Public context feeds and explicit, one-shot TomTom preview."""

import itertools
import json
import math
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

IST = timezone(timedelta(hours=5, minutes=30))
SITES = {
    f["properties"]["id"]: f["geometry"]["coordinates"]
    for f in json.loads(Path("data/sites.geojson").read_text(encoding="utf8"))[
        "features"
    ]
}


def fetch(url, params, attempts=2):
    req = Request(
        url + "?" + urlencode(params),
        headers={
            "User-Agent": "KashiFlow/0.2 (https://github.com/Harshit-0018/KashiFlow)"
        },
    )
    for n in range(attempts):
        try:
            with urlopen(req, timeout=40) as response:
                data = response.read(12_000_001)
                if len(data) > 12_000_000:
                    raise ValueError("Response too large")
                return json.loads(data)
        except HTTPError as e:
            if e.code not in (502, 503, 504) or n == attempts - 1:
                raise RuntimeError(f"HTTP {e.code}") from None
        except (URLError, TimeoutError, OSError):
            if n == attempts - 1:
                raise RuntimeError("Network failure") from None
        time.sleep(3)


def number(value, low, high):
    if (
        type(value) not in (float, int)
        or not math.isfinite(value)
        or not low <= value <= high
    ):
        raise ValueError("Invalid feed measurement")
    return value


def weather():
    lon, lat = SITES["god"]
    d = fetch(
        "https://api.open-meteo.com/v1/forecast",
        {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,precipitation",
            "timezone": "Asia/Kolkata",
        },
    )
    row = d["current"]
    ts = datetime.fromisoformat(row["time"]).replace(tzinfo=IST)
    if (
        d["utc_offset_seconds"] != 19800
        or d["current_units"]["temperature_2m"] != "°C"
        or d["current_units"]["precipitation"] != "mm"
    ):
        raise ValueError("Unexpected weather units or timezone")
    if not -900 <= (datetime.now(IST) - ts).total_seconds() <= 7200:
        raise ValueError("Weather timestamp outside freshness window")
    return [
        (
            ts.isoformat(),
            number(row["temperature_2m"], -60, 65),
            number(row["precipitation"], 0, 1000),
            number(row["interval"], 1, 86400),
            number(d["latitude"], 25, 25.6),
            number(d["longitude"], 82.7, 83.3),
        )
    ]


def roads():
    query = (
        '[out:json][timeout:25];(way["highway"](25.299,83.001,25.322,83.016);'
        'nwr["amenity"="parking"](25.285,82.978,25.335,83.022););out geom;'
    )
    d = fetch("https://overpass-api.de/api/interpreter", {"data": query})
    if d.get("remark") or not d["elements"]:
        raise ValueError("Incomplete or empty Overpass response")
    stamp = datetime.fromisoformat(
        d["osm3s"]["timestamp_osm_base"].replace("Z", "+00:00")
    )
    if stamp.tzinfo is None:
        raise ValueError("Missing OSM time zone")
    rows = []
    for e in d["elements"]:
        if e["type"] not in ("node", "way", "relation") or type(e["id"]) is not int:
            raise ValueError("Invalid OSM object")
        tags = e["tags"]
        feature = "parking" if tags.get("amenity") == "parking" else "highway"
        if feature == "highway" and not tags.get("highway"):
            raise ValueError("Missing road type")
        rows.append(
            (
                stamp.astimezone(IST).isoformat(),
                e["type"],
                e["id"],
                feature,
                json.dumps(e, sort_keys=True, ensure_ascii=False),
            )
        )
    return rows


def distance_to_segment(site, coordinates):
    """Approximate point-to-polyline distance in metres in this small study area."""
    lon, lat = SITES[site]
    points = [
        (
            (number(c["longitude"], -180, 180) - lon) * 100500,
            (number(c["latitude"], -90, 90) - lat) * 111200,
        )
        for c in coordinates
    ]
    if len(points) < 2:
        return None
    result = math.inf
    for (x, y), (u, v) in itertools.pairwise(points):
        dx, dy = u - x, v - y
        t = min(1, max(0, -(x * dx + y * dy) / (dx * dx + dy * dy or 1)))
        result = min(result, math.hypot(x + t * dx, y + t * dy))
    return round(result, 1)


def preview(site, key=None):
    key = key or os.environ.get("TOMTOM_API_KEY")
    if not key:
        raise ValueError(
            "Set TOMTOM_API_KEY only for an authorised account with free quota"
        )
    lon, lat = SITES[site]
    d = fetch(
        "https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/15/json",
        {"point": f"{lat},{lon}", "unit": "kmph", "key": key},
        attempts=1,
    )["flowSegmentData"]
    if type(d["roadClosure"]) is not bool:
        raise ValueError("Missing closure status")
    metres = distance_to_segment(site, d.get("coordinates", {}).get("coordinate", []))
    return {
        "site": site,
        "offset_m": metres,
        "provider": "TomTom",
        "scope": "nearest road, unverified match",
        "received_at": datetime.now(IST).isoformat(),
        "speed_kmh": number(d["currentSpeed"], 0, 350),
        "free_flow_kmh": number(d["freeFlowSpeed"], 0, 350),
        "confidence": number(d["confidence"], 0, 1),
        "closed": d["roadClosure"],
    }
