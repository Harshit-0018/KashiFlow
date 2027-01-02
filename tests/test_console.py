"""Offline public data contracts and local review journal."""

import asyncio
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx

from src import console
from src.server import create_app


class Decisions(unittest.TestCase):
    def test_eligibility_and_replay_clock(self):
        picks = console.decisions()
        self.assertEqual(len(picks), 9)
        self.assertEqual(picks["18:00"]["pick"], "god")
        self.assertEqual(picks["18:05"]["pick"], "gir")
        self.assertIn(
            "Cooldown",
            next(r for r in picks["18:05"]["ranking"] if r["site"] == "god")[
                "excluded"
            ],
        )
        self.assertEqual(
            picks["18:25"]["abstention"], "All eligible scores below threshold"
        )
        self.assertEqual(
            console.state(25)["observations"]["mai"]["access"], "restricted"
        )
        self.assertFalse(console.state(35)["reports"])
        self.assertEqual(console.state(15)["reports"][1]["age"], 5)
        last = {}
        for d in picks.values():
            if not d["pick"]:
                self.assertTrue(d["abstention"])
                continue
            first = d["ranking"][0]
            self.assertEqual(first["site"], d["pick"])
            self.assertFalse(first["excluded"])
            self.assertGreaterEqual(first["score"], console.LIMIT)
            t = int(d["at"][-2:])
            self.assertGreaterEqual(t - last.get(d["pick"], -15), 15)
            last[d["pick"]] = t

    def test_outcomes(self):
        items = console.decisions()
        self.assertEqual(console.reveal(items["18:00"])["result"], "Hit")
        miss = console.reveal(items["18:20"])
        self.assertEqual(miss["result"], "Miss")
        self.assertEqual(miss["missed"], ["son"])
        self.assertEqual(miss["labels"]["mai"], "unknown")
        self.assertEqual(console.reveal(items["18:30"])["result"], "False alert")
        self.assertEqual(console.reveal(items["18:35"])["result"], "No alert")
        self.assertEqual(console.reveal(items["18:40"])["frames"][-1]["at"], "18:55")

    def test_future_cannot_change_decision(self):
        before = console.decisions()["18:00"]
        with (
            patch.dict(console.TRACES, god="000000000000"),
            patch.object(console, "EVENTS", console.EVENTS[:1]),
        ):
            self.assertEqual(before, console.decisions()["18:00"])
            self.assertEqual(console.reveal(before)["result"], "False alert")

    def test_replay_rows_match_model_report(self):
        archive = console.read("replay")
        metrics = console.read("forecast")
        rows = sum(archive.values(), [])
        self.assertEqual(len(archive), 29)
        self.assertEqual(len(rows), metrics["blocks"]["test"]["windows"])
        self.assertTrue(
            all(
                len(r) == 7
                and 0 <= r[0] <= 95
                and r[4] > 0
                and 0 <= r[5] <= 1
                and 0 <= r[6] <= 1
                for r in rows
            )
        )
        mae = sum(abs(r[1] - r[2]) for r in rows) / len(rows)
        self.assertAlmostEqual(mae, metrics["test"]["ridge"]["mae"], places=3)


class API(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path = Path(self.folder.name) / "db.sqlite"
        self.client = self.open_client()
        self.addAsyncCleanup(self.client.aclose)
        self.vote = {
            "decision_id": "evening-v1-20",
            "verdict": "dismiss",
            "note": "Compare Sonarpura",
        }

    def open_client(self):
        return httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(self.path, dist=None)),
            base_url="http://localhost",
        )

    async def test_public_snapshot(self):
        overview = (await self.client.get("/api/overview")).json()
        self.assertFalse(overview["live"])
        self.assertEqual(len(overview["places"]), 6)
        self.assertEqual(len(overview["roads"]), 4)
        self.assertEqual(overview["analysis"]["hours"][18]["excess"], 33.43)
        self.assertEqual(
            (await self.client.get("/api/cascade")).json()["source"], "synthetic"
        )
        date = overview["dates"][0]
        first = (await self.client.get("/api/forecast", params={"date": date})).json()
        self.assertEqual(first, console.read("replay")[date])
        self.assertFalse(self.path.exists())

    async def test_decision_contract(self):
        state = (await self.client.get("/api/replay?at=18:20")).json()
        self.assertEqual(state["source"], "synthetic")
        self.assertEqual(len(state["reports"]), 2)
        pick = (await self.client.get("/api/watch?at=18:20")).json()
        self.assertEqual(pick["pick"], "god")
        self.assertNotIn("outcome", pick)
        self.assertNotIn("labels", state)
        self.assertEqual(
            (await self.client.get("/api/outcome?at=18:20")).json()["result"], "Miss"
        )
        self.assertEqual(
            (await self.client.get("/api/watch?at=18:20&limit=2")).status_code, 422
        )
        for path in (
            "watch?at=19:00",
            "replay?at=18:02",
            "forecast?date=2027-01-02",
            "reviews/fake/export",
        ):
            self.assertEqual((await self.client.get("/api/" + path)).status_code, 404)

    async def test_review_is_immutable_and_exportable(self):
        previous = (await self.client.get("/api/watch?at=18:20")).json()
        stored = await self.client.post("/api/reviews", json=self.vote)
        self.assertEqual(stored.status_code, 201)
        self.assertIn("recorded_at", stored.json())
        duplicate = await self.client.post(
            "/api/reviews", json=dict(self.vote, verdict="accept")
        )
        self.assertEqual(duplicate.status_code, 409)
        async with self.open_client() as other:
            self.assertEqual((await other.get("/api/reviews")).json(), [stored.json()])
            response = await other.get("/api/reviews/evening-v1-20/export")
            self.assertIn("attachment", response.headers["content-disposition"])
            data = response.json()
            self.assertEqual(data["review"], stored.json())
            self.assertEqual(data["decision"], previous)
            self.assertEqual(data["outcome"]["missed"], ["son"])
            self.assertNotIn(self.vote["note"], json.dumps(console.snapshot()))

    async def test_concurrent_review(self):
        results = await asyncio.gather(
            *(self.client.post("/api/reviews", json=self.vote) for _ in range(5))
        )
        self.assertEqual(
            sorted(r.status_code for r in results), [201, 409, 409, 409, 409]
        )

    async def test_input_and_origin_checks(self):
        for override in (
            dict(note="x" * 281),
            dict(verdict="other"),
            dict(pick="god"),
            dict(recorded_at="yesterday"),
        ):
            response = await self.client.post(
                "/api/reviews", json=dict(self.vote, **override)
            )
            self.assertEqual(response.status_code, 422)
        self.assertEqual(
            (
                await self.client.post(
                    "/api/reviews", json=dict(self.vote, decision_id="fake")
                )
            ).status_code,
            404,
        )
        self.assertEqual(
            (
                await self.client.post(
                    "/api/reviews",
                    json=self.vote,
                    headers={"Origin": "https://example.org"},
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.get("/api/overview", headers={"Host": "example.org"})
            ).status_code,
            400,
        )
        self.assertEqual((await self.client.get("/api/reviews")).json(), [])
