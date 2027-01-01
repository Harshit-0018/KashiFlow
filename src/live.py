"""Bounded, attended TomTom sampling for a confirmed Freemium account."""

import argparse
import getpass
import json
import os
import sqlite3
import sys
import time
import warnings
from pathlib import Path

from . import feeds

DB = Path("private/flow.sqlite")
SITES = ("gir", "god", "mai", "son")
DAY_LIMIT, MONTH_LIMIT = 480, 12000
INTERVAL = 300


class Stopped(Exception):
    """Messages here must not include request URLs or credentials."""


def open_log(path):
    path.parent.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS attempts(
            id INTEGER PRIMARY KEY, started INTEGER, site TEXT, status TEXT);
        CREATE INDEX IF NOT EXISTS attempt_time ON attempts(started);
        CREATE TABLE IF NOT EXISTS readings(
            attempt INTEGER PRIMARY KEY, received_at TEXT, site TEXT, speed_kmh REAL,
            free_flow_kmh REAL, confidence REAL, closed INTEGER, offset_m REAL, quality TEXT);
    """)
    return db


def reserve(db, site, ts):
    """Serialise reservations across concurrent runs, including failed attempts."""
    if site not in SITES:
        raise Stopped("Unknown site")
    with db:
        db.execute("BEGIN IMMEDIATE")
        for seconds, limit, msg in [
            (INTERVAL, 1, "Wait five minutes between checks at this site."),
            (86400, DAY_LIMIT, "24-hour local limit reached."),
            (31 * 86400, MONTH_LIMIT, "31-day local limit reached."),
        ]:
            query = "SELECT count(*) FROM attempts WHERE started>?"
            params = [ts - seconds]
            if seconds == INTERVAL:
                query += " AND site=?"
                params.append(site)
            if db.execute(query, params).fetchone()[0] >= limit:
                raise Stopped(msg)
        return db.execute(
            "INSERT INTO attempts(started,site,status) VALUES(?,?,'reserved')",
            (ts, site),
        ).lastrowid


def classify(row):
    if row["offset_m"] is None:
        return "no_geometry"
    if row["offset_m"] > 100:
        return "distant_segment"
    if row["closed"]:
        return "closed"
    if row["confidence"] < 0.7 or row["free_flow_kmh"] <= 0:
        return "low_quality"
    return "nearby_unverified"


def sample(db, site, key, retain=False):
    attempt = reserve(db, site, int(time.time()))
    try:
        r = feeds.preview(site, key)
        r["quality"] = classify(r)
    except Exception as exc:  # noqa: BLE001 - never propagate URLs containing the key
        with db:
            db.execute("UPDATE attempts SET status='failed' WHERE id=?", (attempt,))
        # Only allow known numeric HTTP messages through, never print credentials.
        errors = {
            "HTTP 401": "Check the API key.",
            "HTTP 403": "Check Traffic API access.",
            "HTTP 429": "Quota or rate limit reached. No retry.",
            "HTTP 404": "No segment found for this location.",
        }
        raise Stopped(
            errors.get(str(exc), "Provider or response error. No retry.")
        ) from None
    with db:
        if retain:
            db.execute(
                "INSERT INTO readings VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    attempt,
                    r["received_at"],
                    site,
                    r["speed_kmh"],
                    r["free_flow_kmh"],
                    r["confidence"],
                    r["closed"],
                    r["offset_m"],
                    r["quality"],
                ),
            )
        db.execute("UPDATE attempts SET status='ok' WHERE id=?", (attempt,))
    return r


def session(sites, rounds, freemium, retain, path=DB):
    if not freemium:
        print(
            "Confirm the account shows Freemium first. Then pass --freemium. No request sent.",
            file=sys.stderr,
        )
        return 2
    if (
        not 1 <= len(sites) <= 2
        or len(set(sites)) != len(sites)
        or not 1 <= rounds <= 37
    ):
        print("Choose one or two distinct sites and 1–37 rounds.", file=sys.stderr)
        return 2
    key = os.getenv("TOMTOM_API_KEY", "").strip()
    if not key:
        if not sys.stdin.isatty():
            print("Run in a terminal for hidden key entry.", file=sys.stderr)
            return 2
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass("TomTom key (hidden): ").strip()
        except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
            return 2
    if not key:
        return 2
    print(
        f"At most {rounds * len(sites)} requests. Save readings: {retain}. Ctrl+C stops."
    )
    db = open_log(path)
    try:
        for n in range(rounds):
            if n:
                time.sleep(INTERVAL)
            for i, site in enumerate(sites):
                if i:
                    time.sleep(1.1)
                print(json.dumps(sample(db, site, key, retain)), flush=True)
    except Stopped as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    finally:
        db.close()
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--freemium", action="store_true", help="I checked the account is on Freemium"
    )
    p.add_argument("--sites", nargs="+", choices=SITES, default=["gir"])
    p.add_argument("--rounds", type=int, default=1)
    p.add_argument(
        "--retention-authorized",
        action="store_true",
        help="Use only with separate permission to retain readings for research",
    )
    p.add_argument(
        "--usage", action="store_true", help="Show local rolling usage without a key"
    )
    a = p.parse_args()
    if a.usage:
        db = open_log(DB)
        try:
            for days, cap in [(1, DAY_LIMIT), (31, MONTH_LIMIT)]:
                used = db.execute(
                    "SELECT count(*) FROM attempts WHERE started>?",
                    (int(time.time()) - days * 86400,),
                ).fetchone()[0]
                print(f"{days} day(s) · {used}/{cap} local attempts")
        finally:
            db.close()
        return 0
    return session(a.sites, a.rounds, a.freemium, a.retention_authorized)


if __name__ == "__main__":
    sys.exit(main())
