"""Offline integration tests use the public archive and an isolated in-memory fixture."""

import json
import sqlite3
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from src import collect, forecast
from src import queue_model as q
from src.models import partition

T = datetime.fromisoformat("2026-10-01T18:00:00+05:30")
SERIES = ("gir", "east", "m1", "manual")


def record(t, value, site="gir"):
    return dict(
        observed_at=t.isoformat(),
        site=site,
        approach="east",
        marker_version="m1",
        queue_at_marker=value,
        access="open",
        context="ordinary",
        source_kind="manual",
        received_at=t.isoformat(),
    )


def event(**values):
    row = dict(
        site="ben",
        event_kind="parking_queue",
        known_at=T.isoformat(),
        received_at=T.isoformat(),
        occurred_at=T.isoformat(),
        expires_at=(T + q.STEP).isoformat(),
        verification="verified",
    )
    return {**row, **values}


class TestForecast(unittest.TestCase):
    def test_chronology(self):
        blocks = partition([*range(20), 10, 9, 11])
        self.assertEqual(list(map(len, blocks.values())), [12, 2, 2, 4])
        self.assertEqual(sum(blocks.values(), []), list(range(20)))

    def test_history_excludes_current_future_and_gaps(self):
        data = {T - forecast.STEP: (2, 3, 4)}
        x = forecast.features(data, T)
        data.update({T: (999, 5, 1), T + forecast.STEP: (10, 99, 7)})
        self.assertEqual(x, forecast.features(data, T))
        self.assertEqual(x["recent"][:8], [2, 3, 4, 1, 0, 0, 0, 0])
        del data[T - forecast.STEP]
        self.assertIsNone(forecast.features(data, T))

    def test_frozen_ridge_past_only(self):
        data = forecast.read()
        t = datetime.fromisoformat("2019-10-05T18:00")
        expected = json.loads(Path("reference/forecast.json").read_text())
        result = forecast.replay_ridge(
            expected, {k: v for k, v in data.items() if k < t}, t
        )
        self.assertEqual(result, forecast.replay_ridge(expected, data, t))
        self.assertAlmostEqual(result["ridge_pct"], 37.3, places=1)
        for bad in (T, t.replace(minute=1), t.replace(year=2027)):
            with self.assertRaises(ValueError):
                forecast.replay_ridge(expected, data, bad)

    def test_rebuild_metrics_and_replay(self):
        data = forecast.read()
        report, replay = forecast.run(data)
        self.assertEqual(report["queries"], 137592)
        self.assertEqual(report["quarters"], 13210)
        self.assertEqual(report["blocks"]["test"]["first"], "2019-10-05")
        self.assertEqual(sum(map(len, replay.values())), 2515)
        self.assertEqual(
            report["selected"],
            min(report["validation"], key=lambda k: report["validation"][k]["mae"]),
        )
        self.assertEqual(len(replay), 29)
        self.assertEqual(len(report["training_checks"]), 3)
        self.assertLess(
            report["training_checks"][-1]["last"],
            report["blocks"]["validation"]["first"],
        )
        t = datetime.fromisoformat("2019-10-05T18:00")
        row = next(r for r in replay[str(t.date())] if r[0] == 72)
        self.assertAlmostEqual(
            forecast.replay_ridge(report, data, t)["ridge_pct"], row[2], delta=0.0051
        )
        expected = json.loads(Path("reference/forecast.json").read_text())
        for k, m in report["test"].items():
            self.assertAlmostEqual(m["mae"], expected["test"][k]["mae"], places=3)
        self.assertEqual(
            set(report["xgboost_without"]), {"recent", "calendar", "seasonal"}
        )
        self.assertLess(
            report["high_delay"]["logistic"]["brier"],
            report["high_delay"]["hour"]["brier"],
        )


class TestField(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(collect.SCHEMA)

    def test_waiting_and_source_separation(self):
        self.assertEqual(q.backtest(self.db)["status"], "waiting_for_field_data")
        with self.assertRaises(ValueError):
            q.backtest(self.db, "synthetic")
        self.add_days(1)
        self.assertEqual(q.backtest(self.db, "approved_aggregate")["observations"], 0)
        self.db.execute(
            "UPDATE observations SET marker_version='m2' WHERE observed_at=?",
            (T.isoformat(),),
        )
        with self.assertRaises(ValueError):
            q.backtest(self.db)

    def test_event_gates_and_groups(self):
        later = (T + q.STEP).isoformat()
        events = [
            event(),
            event(verification="unverified"),
            event(expires_at=T.isoformat()),
            event(known_at=later),
            event(received_at=later),
            event(occurred_at=later),
            event(site="das", event_kind="dispersal"),
            event(site="gir", event_kind="incident"),
            event(site="god", event_kind="incident"),
            event(site="das", event_kind="scheduled"),
        ]
        x = q.inputs({}, events, SERIES, T)
        self.assertEqual(x["parking"], [1, 1])
        self.assertEqual(x["reports"], [1, 1])
        self.assertEqual(x["dispersal"], [1, 1])

    def test_current_and_lag_receipts(self):
        prev = T - q.STEP
        records = {(SERIES, prev): record(prev, "1"), (SERIES, T): record(T, "0")}
        self.assertEqual(q.inputs(records, [], SERIES, T)["history"][:2], [1, 1])
        for r in records.values():
            r["received_at"] = (T + q.STEP).isoformat()
        self.assertEqual(q.inputs(records, [], SERIES, T), q.inputs({}, [], SERIES, T))
        self.assertEqual(list(q.examples(records, [])), [])

    def test_episode_onset_and_no_lookahead(self):
        records = {
            (SERIES, T + q.STEP * i): record(T + q.STEP * i, v)
            for i, v in enumerate("00111")
        }
        a, b = q.examples(records, [])
        self.assertEqual(a["episode"], b["episode"])
        self.assertEqual(a["episode"][1], T + 2 * q.STEP)
        self.assertEqual(a["x"], q.inputs({}, [], SERIES, T))
        score = q.policy([a, b], [0.8, 0.9], 0.7)
        self.assertEqual(
            (score["alerts"], score["hits"], score["median_lead_min"]), (1, 1, 10)
        )
        self.assertEqual(score["abstention"], 0.5)
        self.assertEqual(q.policy([a, b], [0.8, 0.9], 0.95)["missed"], 1)

    def test_unknown_consumes_the_slot_and_cooldown_expires(self):
        rows = [
            dict(t=T + i * q.STEP, site=site, y=y, episode=None)
            for i, site, y in [
                (0, "gir", None),
                (0, "god", 0),
                (1, "gir", 0),
                (3, "gir", 0),
            ]
        ]
        score = q.policy(rows, [0.9, 0.8, 0.9, 0.7], 0.5)
        self.assertEqual(
            (score["alerts"], score["unverifiable"], score["unmatched"]), (2, 1, 1)
        )
        self.assertEqual(score["unmatched_per_hour"], 4)

    def test_midnight_and_late_outcomes(self):
        late = T.replace(hour=23, minute=50)
        self.assertEqual(list(q.examples({(SERIES, late): record(late, "0")}, [])), [])
        self.add_days(20)
        self.db.execute(
            "UPDATE observations SET received_at=? WHERE queue_at_marker='1'",
            ((T + timedelta(days=21)).isoformat(),),
        )
        report = q.backtest(self.db)
        self.assertEqual(report["blocks"]["train"]["episodes"], 0)
        self.assertEqual(report["status"], "waiting_for_field_data")

    def add_days(self, n):
        for day in range(n):
            for site in ("gir", "god"):
                for i, v in enumerate("0001100000110000"):
                    stamp = T + timedelta(days=day) + q.STEP * i
                    row = record(stamp, v, site)
                    if day == n - 1:
                        row["context"] = "festival"
                    self.db.execute(
                        "INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?)",
                        tuple(row.values()),
                    )

    def test_real_pipeline_on_in_memory_fixture(self):
        self.add_days(20)
        report = q.backtest(self.db)
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["status"], "exploratory_replay")
        self.assertEqual(report["blocks"]["test"]["episodes"], 16)
        for name in (
            "rotation",
            "site_hour",
            "local_only",
            "logistic",
            "xgboost",
            "without_parking",
            "without_dispersal",
        ):
            result = report["policies"][name]
            self.assertLessEqual(result["test"]["alerts"], result["test"]["slots"])
            self.assertEqual(result["festival_days"]["episodes"], 4)
            self.assertIn(
                result["threshold"],
                [r["threshold"] for r in result["validation_curve"]],
            )
            if name != "rotation":
                self.assertTrue(0 <= result["probability"]["brier"] <= 1)
        self.assertEqual(report["feature_coverage"]["parking"], 0)
