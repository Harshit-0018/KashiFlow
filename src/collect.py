"""KashiFlow Phase 2. Run from the project root with python -m src.collect."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3
import sys

from . import feeds, labels

CONTEXT = "event_id site event_kind occurred_at known_at expires_at verification source_ref".split()
SCHEMA = """
CREATE TABLE IF NOT EXISTS city_hour(
 day TEXT, hour INTEGER, queries INTEGER, distance_m INTEGER, traffic_s INTEGER,
 no_traffic_s INTEGER, PRIMARY KEY(day,hour));
CREATE TABLE IF NOT EXISTS site_hour(
 hour INTEGER, queries INTEGER, distance_m INTEGER, traffic_s INTEGER, no_traffic_s INTEGER,
 site TEXT, PRIMARY KEY(site,hour));
CREATE TABLE IF NOT EXISTS surveys(
 source TEXT, location TEXT, category TEXT, count INTEGER, published_total INTEGER,
 check_total TEXT, PRIMARY KEY(source,location,category));
CREATE TABLE IF NOT EXISTS observations(
 observed_at TEXT,site TEXT,approach TEXT,marker_version TEXT,queue_at_marker TEXT,
 access TEXT,context TEXT,source_kind TEXT,received_at TEXT,
 PRIMARY KEY(observed_at,site,approach,marker_version,source_kind));
CREATE TABLE IF NOT EXISTS events(
 event_id TEXT PRIMARY KEY,site TEXT,event_kind TEXT,occurred_at TEXT,known_at TEXT,
 expires_at TEXT,verification TEXT,source_ref TEXT,received_at TEXT);
CREATE TABLE IF NOT EXISTS weather(
 model_at TEXT PRIMARY KEY,temperature_c REAL,precipitation_mm REAL,interval_s INTEGER,
 lat REAL,lon REAL,received_at TEXT);
CREATE TABLE IF NOT EXISTS osm(
 snapshot_at TEXT,kind TEXT,osm_id INTEGER,feature TEXT,body TEXT,received_at TEXT,
 PRIMARY KEY(snapshot_at,kind,osm_id));
CREATE TABLE IF NOT EXISTS runs(
 run_id INTEGER PRIMARY KEY,source TEXT,finished_at TEXT,status TEXT,added INTEGER);
CREATE VIEW IF NOT EXISTS hourly_profile AS
 SELECT hour, sum(queries) queries, round(3.6*sum(distance_m)/sum(traffic_s),2) speed_kmh,
 round(100.0*sum(traffic_s)/sum(no_traffic_s)-100,2) excess_pct FROM city_hour GROUP BY hour;
"""


def now():
    return datetime.now(feeds.IST).isoformat(timespec="seconds")


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def load_reference(db):
    for table, expected in [('surveys',140),('city_hour',3362),('site_hour',144)]:
        with Path(f"reference/{table}.csv").open(encoding="utf8", newline="") as f:
            reader = csv.reader(f)
            schema = [r[1] for r in db.execute(f"PRAGMA table_info({table})")]
            if next(reader) != schema:
                raise ValueError("Reference header changed")
            rows = [[x or None for x in row] for row in reader]
            if len(rows) != expected:
                raise ValueError("Incomplete reference")
            db.execute(f"DELETE FROM {table}")
            db.executemany(f"INSERT INTO {table} VALUES(?,?,?,?,?,?)", rows)
    if db.execute("SELECT SUM(queries) FROM city_hour").fetchone()[0] != 137592:
        raise ValueError("Archive count mismatch")


def stamp(value):
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() != feeds.IST.utcoffset(None) or dt.microsecond:
        raise ValueError("Expected ISO time with +05:30 and whole seconds")
    return dt.isoformat()


def identifier(token):
    if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,63}", token):
        raise ValueError("Use short alphanumeric IDs, hyphens and underscores only")
    return token


def add_file(db, path, event=False):
    table = 'events' if event else 'observations'
    received = now()
    with path.open(encoding="utf-8-sig", newline="") as f:
        if event:
            data = csv.DictReader(f)
            if data.fieldnames != CONTEXT:
                raise ValueError("Use data/context.csv headers")
            rows = []
            for r in data:
                if None in r or not all(r.values()):
                    raise ValueError("Invalid event columns")
                identifier(r['event_id'])
                identifier(r['event_kind'])
                if r['site'] not in feeds.SITES or r['verification'] not in ('verified','unverified'):
                    raise ValueError("Invalid event site or verification")
                for k in ('known_at','occurred_at','expires_at'):
                    r[k] = stamp(r[k])
                if r['occurred_at'] >= r['expires_at'] or r['known_at'] > received:
                    raise ValueError("Invalid event chronology")
                rows.append(tuple(r[c] for c in CONTEXT))
        else:
            rows = []
            for (_, dt), r in labels.read_rows(f).items():
                identifier(r["approach"])
                identifier(r["marker_version"])
                r["observed_at"] = dt.isoformat()
                if r["source_kind"] == "synthetic" or r["observed_at"] > received:
                    raise ValueError("Synthetic or future observation in field file")
                rows.append(tuple(r[k] for k in labels.FIELDS))
    if not rows:
        raise ValueError("No input records")
    where = "event_id=?" if event else "observed_at=? AND site=? AND approach=? AND marker_version=? AND source_kind=?"
    for row in rows:
        key = row[:1] if event else (*row[:4],row[7])
        existing = db.execute(f"SELECT * FROM {table} WHERE {where}", key).fetchone()
        if existing:
            if existing[:-1] != row:
                raise ValueError("Conflicting duplicate. Original record preserved.")
            continue
        db.execute(f"INSERT INTO {table} VALUES(?,?,?,?,?,?,?,?,?)", (*row, received))


def snapshot(db, source):
    rows = feeds.weather() if source == 'weather' else feeds.roads()
    slots = ",".join(["?"] * (len(rows[0])+1))
    received = now()
    db.executemany(f"INSERT OR IGNORE INTO {source} VALUES({slots})", ((*row,received) for row in rows))


def active(db, cutoff):
    return list(db.execute("""SELECT event_id, site, event_kind FROM events
        WHERE verification='verified' AND known_at<=? AND received_at<=?
        AND occurred_at<=? AND expires_at>? ORDER BY event_id""", [stamp(cutoff)]*4))


def export(db, folder):
    folder.mkdir(parents=True, exist_ok=True)
    field = {}
    for row in db.execute("SELECT * FROM observations"):
        values = dict(zip(labels.FIELDS, row))
        field[(tuple(row[1:4])+(row[7],), datetime.fromisoformat(row[0]))] = values
    with (folder / "labelled.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=labels.FIELDS+["new_queue_15m"])
        w.writeheader()
        w.writerows(labels.outcomes(field))
    for name, order in [('hourly_profile','hour'), ('weather','model_at'), ('runs','run_id')]:
        with (folder / (name+'.csv')).open("w", newline="", encoding="utf8") as f:
            result = db.execute(f"SELECT * FROM {name} ORDER BY {order}")
            w = csv.writer(f)
            w.writerow([x[0] for x in result.description])
            w.writerows(result)


def run(db, name, action):
    before = db.total_changes
    try:
        with db:
            action()
            count = db.total_changes-before
            db.execute("INSERT INTO runs VALUES(NULL,?,?,?,?)", (name,now(),"ok",count))
        print(f"{name} · {count} rows written")
        return True
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, sqlite3.Error, csv.Error, StopIteration) as e:
        with db:
            db.execute("INSERT INTO runs VALUES(NULL,?,?,?,0)", (name,now(),"failed"))
        print(f"{name} failed ({type(e).__name__}) {e}", file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=Path("private/kashi.sqlite"))
    sub = parser.add_subparsers(dest="command",required=True)
    for name in ("init","weather","osm","status"):
        sub.add_parser(name)
    for name in ("observations","events"):
        sub.add_parser(name).add_argument("file",type=Path)
    sub.add_parser("export").add_argument("--folder",type=Path,default=Path("private/export"))
    sub.add_parser("active").add_argument("cutoff")
    sub.add_parser("preview").add_argument("site",choices=["gir","god","mai","son"])
    args = parser.parse_args()
    c = args.command
    if c == "preview":
        try:
            print(json.dumps(feeds.preview(args.site)))
            return 0
        except Exception as e:
            # Never print a credential-bearing request or a provider response.
            print(f"TomTom preview unavailable ({type(e).__name__}). Check key, coverage and quota.",file=sys.stderr)
            return 1
    db = connect(args.db)
    try:
        if c == "status":
            print(json.dumps({name:db.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                              for name in ("city_hour","site_hour","surveys","weather","osm","observations","events","runs")}))
        elif c == "active":
            print(json.dumps(active(db,args.cutoff)))
        elif c == "export":
            export(db,args.folder)
        else:
            actions = {"init":lambda:load_reference(db),"weather":lambda:snapshot(db,c),
                       "osm":lambda:snapshot(db,c),"observations":lambda:add_file(db,args.file),
                       "events":lambda:add_file(db,args.file,True)}
            return int(not run(db,c,actions[c]))
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
