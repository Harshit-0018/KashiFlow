"""Offline controls, timing checks, exact integrals and field replay."""

import json
import math
import sqlite3
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from src import cascade as c
from src import collect
from src import hawkes as h
from src import queue_model as q

T = datetime.fromisoformat("2026-10-01T18:00:00+05:30")
SERIES = ("gir", "east", "m1", "manual")


def readings(seq, site="gir", start=T):
    rows = {}
    for i, v in enumerate(seq):
        t = start + i * q.STEP
        key = (site, *SERIES[1:])
        rows[key, t] = dict(
            observed_at=t.isoformat(),
            site=site,
            approach="east",
            marker_version="m1",
            queue_at_marker=v,
            access="open",
            context="ordinary",
            source_kind="manual",
            received_at=t.isoformat(),
        )
    return rows


class TestCascade(unittest.TestCase):
    def test_confirmation_latency_and_decay(self):
        records = readings("011110")
        log = c.signals(records, [])
        self.assertFalse(c.active(log, T + q.STEP))
        self.assertEqual(c.active(log, T + 2 * q.STEP), {("gir", T + q.STEP)})
        self.assertEqual(len(c.active(log, T + 4 * q.STEP)), 1)
        self.assertEqual(
            c.features(
                log,
                dict(t=T + 4 * q.STEP, site="god"),
                [("gir", "god"), ("gir", "son")],
                15,
            ),
            [0.5, 0],
        )
        records[SERIES, T + 2 * q.STEP]["received_at"] = (T + 4 * q.STEP).isoformat()
        self.assertFalse(c.active(c.signals(records, []), T + 3 * q.STEP))
        self.assertFalse(c.active(log, T + timedelta(days=1)))

    def test_open_views_required(self):
        for seq in ("11111", "0101", ["0", "unknown", "1"], "01"):
            self.assertFalse(c.signals(readings(seq), []))
        records = readings("011")
        records[SERIES, T + q.STEP]["access"] = "restricted"
        self.assertFalse(c.signals(records, []))

    def test_context_expiry_and_duplicate_reports(self):
        event = dict(
            event_kind="parking_queue",
            site="ben",
            occurred_at=T.isoformat(),
            known_at=(T + q.STEP).isoformat(),
            received_at=(T + 2 * q.STEP).isoformat(),
            expires_at=(T + 3 * q.STEP).isoformat(),
            verification="verified",
        )
        log = c.signals(
            {},
            [
                event,
                event,
                dict(event, site="das", event_kind="scheduled"),
                dict(
                    event, site="das", event_kind="dispersal", verification="unverified"
                ),
            ],
        )
        self.assertEqual(
            [len(c.active(log, T + i * q.STEP)) for i in range(4)], [0, 0, 1, 0]
        )

    def test_only_training_pairs(self):
        rows = []
        records = {}
        for i in range(3):
            t = T + timedelta(days=i)
            records.update(readings("011", start=t))
            rows.append(dict(t=t + q.STEP * 2, site="god", y=0))
        log = c.signals(records, [])
        self.assertEqual(c.edges(rows, log, records), {})
        for i in range(3):
            records.update(readings("000", site="god", start=T + timedelta(days=i)))
        self.assertEqual(c.edges(rows[:2], log, records), {})
        self.assertEqual(c.edges(rows, log, records), {("gir", "god"): 3})

    def test_paired_replay_and_future_isolation(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(collect.SCHEMA)
        for day in range(20):
            for site, seq in [
                ("gir", "0011000000110000000"),
                ("god", "0000011000000110000"),
            ]:
                for r in readings(seq, site, T + timedelta(days=day)).values():
                    db.execute(
                        "INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?)",
                        tuple(r.values()),
                    )
        report = q.backtest(db, experiment=c.experiment)
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["status"], "retrospective_only")
        self.assertIn(report["half_life_minutes"], h.HALVES)
        self.assertFalse(report["stable_gain"])
        self.assertFalse(report["enabled"])
        self.assertEqual(
            len({m["test"]["slots"] for m in report["policies"].values()}), 1
        )
        for m in report["policies"].values():
            self.assertLessEqual(m["test"]["alerts"], m["test"]["slots"])
        db.execute(
            "UPDATE observations SET queue_at_marker='0' WHERE observed_at>=?",
            ((T + timedelta(days=16)).isoformat(),),
        )
        changed = q.backtest(db, experiment=c.experiment)
        for name in (
            "half_life_minutes",
            "reference",
            "validation_curves",
            "paired_training_onsets",
        ):
            self.assertEqual(report[name], changed[name])
        db.execute("DELETE FROM observations WHERE site='god'")
        self.assertEqual(
            q.backtest(db, experiment=c.experiment)["status"],
            "waiting_for_paired_onsets",
        )

    def test_no_fallback(self):
        with TemporaryDirectory() as folder:
            report = c.field(Path(folder), "manual")
            self.assertFalse(report["enabled"])
            self.assertEqual(report["queue"]["status"], "waiting_for_field_data")
            self.assertEqual(report["hawkes"]["status"], "waiting_for_precise_onsets")


class TestHawkes(unittest.TestCase):
    def test_simultaneous_and_boundary_mass(self):
        events = ((0.0, 0), (0.0, 1), (15.0, 1))
        rows, mass = h.design(h.Session("2000-01-01", 18, 19, events), 2, 15)
        self.assertTrue(np.all(rows[0][2] == 0) and np.all(rows[1][2] == 0))
        np.testing.assert_allclose(rows[2][2], [math.log(2) / 30] * 2)
        np.testing.assert_allclose(mass, [1 - 2**-4, 2 - 2**-4 - 2**-3])

    def test_likelihood_includes_quiet_time(self):
        model = h.Model(15, np.full((24, 2), 0.05), np.zeros((2, 2)))
        self.assertAlmostEqual(model.score(h.Session("2000-01-01", 18, 19, ())), -6.0)
        self.assertAlmostEqual(
            model.score(h.Session("2000-01-01", 18, 19, ((1, 0),))),
            math.log(0.05) - 6.0,
        )

    def test_continuous_contract(self):
        data = h.simulate(0.5, days=1)
        session = data["sessions"][0]
        self.assertFalse(h.study(data)["enabled"])
        for changes in (
            dict(onsets=[[10800, "gir"]]),
            dict(onsets=[[42, "god"]] * 2),
            dict(onsets=[[1, "ben"]]),
            dict(continuous=False),
            dict(end_hour=17),
        ):
            with self.assertRaises(ValueError):
                h.parse_sessions(dict(data, sessions=[dict(session, **changes)]))
        with self.assertRaises(ValueError):
            h.parse_sessions(dict(data, sessions=[session, session]))
        with self.assertRaises(ValueError):
            h.parse_sessions(dict(data, resolution="five_minutes"))

    def test_refuse_grid_and_insufficient_support(self):
        data = h.simulate(0.5, days=50)
        for s in data["sessions"]:
            s["onsets"] = [(300, "gir"), (600, "god")]
        self.assertEqual(h.study(data)["status"], "waiting_for_precise_onsets")
        for s in data["sessions"]:
            s["onsets"] = []
        self.assertEqual(h.study(data)["status"], "waiting_for_precise_onsets")

    def test_direction_and_negative_control(self):
        demo = c.demo()
        self.assertEqual(demo["source"], "synthetic")
        for name, study in demo["cases"].items():
            w = np.array(study["source_to_target"])
            self.assertLessEqual(w.sum(axis=0).max(), h.CAP + 1e-5)
            self.assertLess(study["spectral_radius"], 1)
            self.assertFalse(study["enabled"])
            if name.endswith("linked"):
                self.assertGreater(w[0, 1], w[1, 0] + 0.3)
            else:
                self.assertFalse(study["stable_gain"])
        self.assertTrue(demo["cases"]["365-linked"]["stable_gain"])
        self.assertFalse(demo["cases"]["120-linked"]["stable_gain"])
        saved = json.loads(Path("reference/cascade.json").read_text())
        for name, study in demo["cases"].items():
            self.assertEqual(study["stable_gain"], saved["cases"][name]["stable_gain"])
            np.testing.assert_allclose(
                study["source_to_target"],
                saved["cases"][name]["source_to_target"],
                atol=1e-4,
            )
        self.assertEqual(demo["directed_metres"]["gir"]["god"], 580)
        self.assertEqual(demo["directed_metres"]["god"]["gir"], 302)

    def test_holdout_cannot_refit(self):
        data = h.simulate(0.5, days=50)
        report = h.study(data)
        for s in data["sessions"][40:]:
            s["onsets"] = []
        modified = h.study(data)
        self.assertFalse(modified["stable_gain"])
        for key in (
            "source_to_target",
            "half_life_minutes",
            "validation_log_likelihood",
        ):
            self.assertEqual(report[key], modified[key])
        self.assertNotEqual(
            report["test_log_likelihood"], modified["test_log_likelihood"]
        )
