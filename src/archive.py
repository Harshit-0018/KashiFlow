"""Reproduce the Varanasi subset of Akbar et al. (2023), Zenodo 10499064.

Only the two relevant ZIP members are read. The optional rebuild needs pandas
and requests. Chunk files and row-level research data stay in private/.
"""
from pathlib import Path
import json
import struct
import time
import zlib

import pandas as pd
import requests

URL = "https://zenodo.org/records/10499064/files/GM_trips.zip"
SIZE = 1637892703
# Local header start, next header, CRC32 from the published ZIP central directory.
MEMBERS = {
    "alltrips_India.dta": (39, 103333373, 2179910697),
    "world_main_India_precleaned.dta": (246325916, 540762107, 369247215),
}
CITY = 21433  # working_cities_India.dta, Zenodo 10480842
ROOT = Path("private/archive")


def fetch_part(start, stop):
    name = ROOT / f"part{start}"
    if name.exists() and name.stat().st_size == stop - start:
        return name.read_bytes()
    for attempt in range(3):
        try:
            with requests.get(URL, headers={"Range": f"bytes={start}-{stop-1}"},
                              stream=True, timeout=90) as r:
                r.raise_for_status()
                if r.status_code != 206 or r.headers.get("Content-Range") != f"bytes {start}-{stop-1}/{SIZE}":
                    raise ValueError("Expected pinned byte range. Recheck archive version.")
                data = r.content
                if len(data) != stop - start:
                    raise ValueError("Incomplete byte range")
                name.write_bytes(data)
                return data
        except requests.RequestException as e:
            if attempt == 2 or (e.response is not None and e.response.status_code < 500):
                raise
            time.sleep(2 ** (attempt+1))


def member(filename):
    start, stop, checksum = MEMBERS[filename]
    target = ROOT / filename
    inflater = zlib.decompressobj(-15)
    crc = 0
    tmp = target.with_suffix(".tmp")
    with tmp.open("wb") as out:
        for pos in range(start, stop, 16_000_000):
            payload = fetch_part(pos, min(stop, pos + 16_000_000))
            if pos == start:
                n, extra = struct.unpack("<HH", payload[26:30])
                if payload[:4] != b"PK\x03\x04" or payload[30:30+n].decode() != "GM_trips/" + filename:
                    raise ValueError("Unexpected ZIP member")
                payload = payload[30+n+extra:]
            chunk = inflater.decompress(payload)
            crc = zlib.crc32(chunk, crc)
            out.write(chunk)
    if not inflater.eof or crc != checksum:
        raise ValueError(f"CRC failed for {filename}. Clear cached parts and retry.")
    tmp.replace(target)
    return target


def select_rows(routes, observations):
    if not routes.tripid.is_unique or routes.empty or not routes.tz.eq('Asia/Kolkata').all():
        raise ValueError("Unexpected route identifiers or time zone")
    merged = observations.merge(routes, on="tripid", validate="many_to_one")
    valid = merged.loc[(merged.route_rank == 1) & (merged['mode'] == 0)
                       & (merged.dist_m > 0) & (merged.traffic_s > 0)
                       & (merged.notraffic_s > 0) & merged.querytime_min.between(0, 1439)
                       & merged.querytime_s.between(0, 59)].copy()
    valid["day"] = pd.to_datetime(valid.date.astype(int).astype(str), format="%Y%m%d").dt.strftime("%Y-%m-%d")
    valid["hour"] = (valid.querytime_min // 60).astype(int)
    return valid.drop_duplicates(subset=["tripid", "day", "querytime_min", "querytime_s"])


def summarize(df, keys):
    out = df.groupby(keys, sort=True).agg(
        queries=("tripid","size"), distance_m=("dist_m","sum"),
        traffic_s=("traffic_s","sum"), no_traffic_s=("notraffic_s","sum"))
    return out.astype("int64").reset_index()


def close_to(df, lon, lat):
    def squared(side):
        return ((df['lat_' + side] - lat)*111200)**2 + ((df['lon_' + side] - lon)*100500)**2
    return (squared("orig") <= 500**2) | (squared("dest") <= 500**2)


def build():
    ROOT.mkdir(parents=True, exist_ok=True)
    def chunks(name):
        return pd.read_stata(member(name), chunksize=200000, convert_categoricals=False)
    routes = pd.concat([x.loc[x.citycode == CITY] for x in chunks("alltrips_India.dta")])
    obs = pd.concat([x.loc[x.tripid.isin(routes.tripid)] for x in chunks("world_main_India_precleaned.dta")])
    valid = select_rows(routes, obs)
    if valid.empty or not valid.day.str.startswith("2019-").all():
        raise ValueError("Unexpected year or no usable rows")
    valid.to_csv(ROOT/"queries.csv.gz", index=False)
    summarize(valid, ["day", "hour"]).to_csv(ROOT/"city_hour.csv", index=False)
    sites = json.loads(Path("data/sites.geojson").read_text())["features"]
    profiles = []
    union = pd.Series(False, index=valid.index)
    for site in sites:
        mask = close_to(valid, *site["geometry"]["coordinates"])
        union |= mask
        profiles.append(summarize(valid[mask], ["hour"]).assign(site=site["properties"]["id"]))
    pd.concat(profiles).to_csv(ROOT/"site_hour.csv", index=False)
    report = dict(citycode=CITY, route_definitions=len(routes), matched_rows=len(obs),
                  unique_valid_queries=len(valid), distinct_routes=int(valid.tripid.nunique()),
                  near_any_site=int(union.sum()), first_day=valid.day.min(), last_day=valid.day.max(),
                  days=int(valid.day.nunique()))
    (ROOT/"archive.json").write_text(json.dumps(report, indent=2)+"\n")
    print(report)


if __name__ == "__main__":
    build()
