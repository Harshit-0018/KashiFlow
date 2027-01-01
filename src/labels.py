"""Build 15-minute outcomes for one fixed inbound approach per site. Python 3.10+."""
from datetime import datetime, timedelta
import csv
import sys

FIELDS = "observed_at site approach marker_version queue_at_marker access context source_kind".split()


def read_rows(stream):
    reader = csv.DictReader(stream)
    if reader.fieldnames != FIELDS:
        raise ValueError("Use data/observations.csv headers in order")
    rows = {}
    for n, row in enumerate(reader, 2):
        if None in row or any(not v or not v.strip() for v in row.values()):
            raise ValueError(f"Row {n}: wrong column count or blank value")
        stamp = datetime.fromisoformat(row["observed_at"])
        if stamp.utcoffset() != timedelta(hours=5, minutes=30) or stamp.minute % 5 or stamp.second or stamp.microsecond:
            raise ValueError(f"Row {n}: expected a five-minute IST boundary")
        for field, choices in {
            "site": ("god", "gir", "mai", "son"),
            "queue_at_marker": ("0", "1", "unknown"),
            "access": ("open", "restricted", "unknown"),
            "context": ("ordinary", "ghat", "parking", "access_change", "festival", "unknown"),
            "source_kind": ("manual", "approved_aggregate", "synthetic"),
        }.items():
            if row[field] not in choices:
                raise ValueError(f"Row {n}: invalid {field}")
        series = tuple(row[k] for k in ("site", "approach", "marker_version", "source_kind"))
        if (series, stamp) in rows:
            raise ValueError(f"Row {n}: duplicate observation")
        rows[series, stamp] = row
    if len({s[-1] for s, _ in rows}) > 1:
        raise ValueError("Keep each source type in a separate file")
    return rows


def outcomes(rows):
    for series, t in sorted(rows):
        current = rows[series, t]
        window = [rows.get((series, t + timedelta(minutes=m))) for m in (0, 5, 10, 15)]
        if current["access"] != "open" or current["queue_at_marker"] != "0":
            outcome = "ineligible"
        elif any(not r or r["access"] != "open" or r["queue_at_marker"] == "unknown" for r in window):
            outcome = "unknown"
        else:
            seq = "".join(r["queue_at_marker"] for r in window[1:])
            outcome = "1" if "11" in seq else "0"
        yield {**current, "new_queue_15m": outcome}


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as stream:
        records = read_rows(stream)
    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS + ["new_queue_15m"])
    writer.writeheader()
    writer.writerows(outcomes(records))
