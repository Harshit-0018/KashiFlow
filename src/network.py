"""Extract an offline directed research network from the latest complete OSM import."""

import argparse
import csv
import itertools
import json
import math
import sqlite3
from collections import defaultdict
from heapq import heappop, heappush
from pathlib import Path

from .feeds import SITES

ROAD = {
    "primary",
    "secondary",
    "tertiary",
    "residential",
    "unclassified",
    "living_street",
    "trunk",
    "motorway",
    "service",
}
ROAD |= {t + "_link" for t in ROAD}
PILOT = ("gir", "god", "mai", "son")
STREETS = Path("reference/streets.json")


def direction(tags):
    kind = tags.get("highway")
    if kind not in ROAD or tags.get("area") == "yes":
        return None
    access = next(
        (
            tags[k]
            for k in ("motorcar", "motor_vehicle", "vehicle", "access")
            if k in tags
        ),
        "yes",
    )
    if access not in ("yes", "permissive", "designated") or tags.get("service") in (
        "parking_aisle",
        "driveway",
        "emergency_access",
    ):
        return None
    if any(
        k in tags
        for k in (
            "access:conditional",
            "motor_vehicle:conditional",
            "oneway:conditional",
        )
    ):
        return None
    default = (
        "yes" if tags.get("junction") == "roundabout" or kind == "motorway" else "no"
    )
    flag = tags.get("oneway:motor_vehicle", tags.get("oneway", default))
    return {"yes": 1, "1": 1, "true": 1, "no": 0, "0": 0, "false": 0, "-1": -1}.get(
        flag
    )


def snapshot(db):
    at = db.execute(
        "SELECT max(snapshot_at) FROM osm WHERE feature='highway'"
    ).fetchone()[0]
    if not at:
        raise ValueError("Run python -m src.collect osm first")
    ids, nodes, ways = {}, [], []
    fetched = 0
    for (body,) in db.execute(
        "SELECT body FROM osm WHERE snapshot_at=? AND feature='highway' ORDER BY osm_id",
        (at,),
    ):
        way = json.loads(body)
        fetched += 1
        sense = direction(way["tags"])
        if sense is None:
            continue
        path = []
        if len(way["nodes"]) < 2:
            raise ValueError("Incomplete way")
        for nid, point in zip(way["nodes"], way["geometry"], strict=True):
            xy = [round((point["lon"] - 83) * 1e7), round((point["lat"] - 25.3) * 1e7)]
            if nid not in ids:
                ids[nid] = len(nodes)
                nodes.append(xy)
            if nodes[ids[nid]] != xy:
                raise ValueError("Conflicting OSM node coordinates")
            path.append(ids[nid])
        major = way["tags"]["highway"].split("_")[0] in (
            "primary",
            "secondary",
            "tertiary",
            "trunk",
        )
        ways.append([way["id"], sense, int(major), path])
    if not ways:
        raise ValueError("No usable road ways")
    return {
        "source": "© OpenStreetMap contributors · ODbL 1.0 · https://www.openstreetmap.org/copyright",
        "at": at,
        "fetched": fetched,
        "nodes": nodes,
        "ways": ways,
    }


def distance(a, b):
    return math.hypot((a[0] - b[0]) * 100500, (a[1] - b[1]) * 111200)


def shortest(graph, start):
    dist = {start: 0.0}
    todo = [(0.0, start)]
    while todo:
        cost, u = heappop(todo)
        if cost != dist[u]:
            continue
        for v, length in graph[u].items():
            if cost + length < dist.get(v, math.inf):
                dist[v] = cost + length
                heappush(todo, (dist[v], v))
    return dist


def build(data):
    coords = [(83 + x / 1e7, 25.3 + y / 1e7) for x, y in data["nodes"]]
    graph = {i: {} for i in range(len(coords))}
    neighbors = defaultdict(set)
    for _, sense, _, path in data["ways"]:
        for u, v in itertools.pairwise(path):
            if u == v:
                continue
            length = distance(coords[u], coords[v])
            if sense >= 0:
                graph[u][v] = length
            if sense <= 0:
                graph[v][u] = length
            neighbors[u].add(v)
            neighbors[v].add(u)
    return coords, graph, neighbors


def analyze(data):
    coords, graph, neighbors = build(data)
    # Limit the search for a study junction to a 150 m radius.
    crossings = [i for i in graph if len(neighbors[i]) >= 3]
    sites = {}
    for site in PILOT:
        if not crossings:
            continue
        d, node = min((distance(SITES[site], coords[i]), i) for i in crossings)
        if d <= 150:
            sites[site] = {
                "node": node,
                "offset_m": round(d, 1),
                "arms": len(neighbors[node]),
            }
    for site, meta in sites.items():
        distances = shortest(graph, meta["node"])
        meta["to_m"] = {
            s: round(distances[t["node"]]) if t["node"] in distances else None
            for s, t in sites.items()
            if s != site
        }
    unseen = set(graph)
    components = []
    while unseen:
        stack = [unseen.pop()]
        size = 0
        while stack:
            size += 1
            for v in neighbors[stack.pop()]:
                if v in unseen:
                    unseen.remove(v)
                    stack.append(v)
        components.append(size)
    return {
        "at": data["at"],
        "ways": len(data["ways"]),
        "nodes": len(graph),
        "directed_edges": sum(len(g) for g in graph.values()),
        "junctions": len(crossings),
        "weak_components": len(components),
        "largest_component": max(components, default=0),
        "sites": sites,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Replace street snapshot from private SQLite",
    )
    args = parser.parse_args()
    if args.refresh:
        db = sqlite3.connect("file:private/kashi.sqlite?mode=ro", uri=True)
        try:
            data = snapshot(db)
        finally:
            db.close()
        STREETS.write_text(
            json.dumps(data, separators=(",", ":")) + "\n", encoding="utf8"
        )
    data = json.loads(STREETS.read_text(encoding="utf8"))
    report = analyze(data)
    print(json.dumps(report, indent=2))
    folder = Path("private/export")
    folder.mkdir(exist_ok=True, parents=True)
    coords, graph, _ = build(data)
    with (folder / "edges.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "from_node",
                "to_node",
                "metres",
                "from_lon",
                "from_lat",
                "to_lon",
                "to_lat",
            ]
        )
        for u, links in graph.items():
            for v, metres in links.items():
                writer.writerow([u, v, round(metres, 2), *coords[u], *coords[v]])


if __name__ == "__main__":
    main()
