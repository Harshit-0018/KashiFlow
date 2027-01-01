import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src import collect, feeds, live, quality


def response():
    x, y = feeds.SITES["gir"]
    return {
        "flowSegmentData": {
            "roadClosure": False,
            "currentSpeed": 19,
            "freeFlowSpeed": 33,
            "confidence": 0.88,
            "coordinates": {
                "coordinate": [
                    {"longitude": x + d, "latitude": y} for d in (-0.001, 0.001)
                ]
            },
        }
    }


class TestFlow(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.path = self.root / "flow.sqlite"
        self.db = live.open_log(self.path)
        self.addCleanup(self.db.close)

    def test_rolling_reservations(self):
        live.reserve(self.db, "gir", 0)
        another = live.open_log(self.path)
        with self.assertRaises(live.Stopped):
            live.reserve(another, "gir", 299)
        another.close()
        live.reserve(self.db, "gir", 300)
        with patch.object(live, "DAY_LIMIT", 2):
            with self.assertRaises(live.Stopped):
                live.reserve(self.db, "god", 86399)
            live.reserve(self.db, "god", 86400)
        with patch.object(live, "MONTH_LIMIT", 3):
            with self.assertRaises(live.Stopped):
                live.reserve(self.db, "gir", 86401)
            live.reserve(self.db, "gir", 31 * 86400)

    @patch("src.feeds.fetch", return_value=response())
    def test_default_does_not_retain(self, fetch):
        r = live.sample(self.db, "gir", "private-token")
        self.assertEqual(r["quality"], "nearby_unverified")
        self.assertEqual(r["offset_m"], 0)
        self.assertEqual(fetch.call_args.args[1]["unit"], "kmph")
        self.assertEqual(fetch.call_args.kwargs["attempts"], 1)
        self.assertEqual(quality.report(self.root)["flow"]["retained"], 0)
        self.assertNotIn("private-token", " ".join(self.db.iterdump()))

    @patch("src.feeds.fetch", return_value=response())
    def test_retention_separate_from_ground_truth(self, fetch):
        r = live.sample(self.db, "god", "private-token", True)
        self.assertGreater(r["offset_m"], 0)
        self.assertEqual(quality.report(self.root)["flow"]["retained"], 1)
        self.assertFalse((self.root / "kashi.sqlite").exists())
        self.assertNotIn("private-token", " ".join(self.db.iterdump()))

    def test_confidence_and_distance_flags(self):
        row = {"confidence": 0.3, "closed": False, "offset_m": 1, "free_flow_kmh": 30}
        self.assertEqual(live.classify(row), "low_quality")
        self.assertEqual(live.classify(dict(row, closed=True)), "closed")
        self.assertEqual(live.classify(dict(row, offset_m=None)), "no_geometry")
        self.assertEqual(live.classify(dict(row, offset_m=200)), "distant_segment")

    @patch("src.feeds.fetch")
    def test_no_confirmation_no_network(self, fetch):
        with redirect_stderr(StringIO()):
            self.assertEqual(live.session(["gir"], 1, False, False, self.path), 2)
            self.assertEqual(live.session(["gir", "gir"], 1, True, False, self.path), 2)
            self.assertEqual(live.session(["gir"], 38, True, False, self.path), 2)
        fetch.assert_not_called()

    @patch.dict(os.environ, {}, clear=True)
    @patch("src.live.sys.stdin.isatty", return_value=True)
    @patch("src.live.getpass.getpass", return_value="private-token")
    @patch("src.feeds.fetch", side_effect=RuntimeError("HTTP 429"))
    def test_stop_at_quota(self, fetch, prompt, tty):
        output = StringIO()
        with redirect_stderr(output), redirect_stdout(output):
            self.assertEqual(
                live.session(["gir", "god"], 37, True, False, self.path), 1
            )
        self.assertIn("Quota", output.getvalue())
        self.assertNotIn("private-token", output.getvalue())
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(quality.report(self.root)["flow"]["attempts"], {"failed": 1})

    @patch("src.feeds.fetch", side_effect=ValueError("URL with private-token"))
    def test_bad_response_not_echoed(self, fetch):
        with self.assertRaises(live.Stopped) as err:
            live.sample(self.db, "gir", "private-token")
        self.assertNotIn("private-token", str(err.exception))

    @patch.dict(os.environ, {"TOMTOM_API_KEY": "fixture"})
    @patch("src.live.time.time", side_effect=[0, 1, 302, 303])
    @patch("src.live.time.sleep")
    @patch("src.feeds.fetch", return_value=response())
    def test_bounded_session(self, fetch, sleep, clock):
        with redirect_stdout(StringIO()):
            self.assertEqual(live.session(["gir", "god"], 2, True, False, self.path), 0)
        self.assertEqual(fetch.call_count, 4)
        self.assertIn((300,), [call.args for call in sleep.call_args_list])

    def test_field_windows_are_not_episodes(self):
        db = collect.connect(self.root / "kashi.sqlite")
        for site in ["gir", "god"]:
            for i, bit in enumerate("00111"):
                db.execute(
                    "INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        f"2026-01-01T18:{5 * i:02}:00+05:30",
                        site,
                        "in",
                        "v1",
                        bit,
                        "open",
                        "ordinary",
                        "manual",
                        "2026-01-01",
                    ),
                )
        result = quality.field_quality(db)
        self.assertEqual(result["series"][0]["observed_onsets"], 1)
        self.assertEqual(result["series"][0]["labels"]["1"], 2)
        self.assertEqual(result["paired_open_slots"]["manual"], 5)
        db.close()
