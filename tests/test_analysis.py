import json
import unittest
from pathlib import Path

from src import analysis as a
from src import network as n


class TestAtlas(unittest.TestCase):
    def test_direction_and_access(self):
        for tag in ("footway", "steps", "pedestrian", "construction", "path"):
            self.assertIsNone(n.direction({"highway": tag}))
        base = {"highway": "residential"}
        for attrs in [
            {"access": "private"},
            {"motor_vehicle": "no"},
            {"oneway": "reversible"},
            {"area": "yes"},
        ]:
            self.assertIsNone(n.direction(dict(base, **attrs)))
        self.assertEqual(n.direction(dict(base, oneway="-1")), -1)
        self.assertEqual(n.direction(dict(base, junction="roundabout")), 1)
        self.assertEqual(n.direction(dict(base, junction="roundabout", oneway="no")), 0)

    def test_network_respects_node_ids_and_oneway(self):
        data = {
            "nodes": [[0, 0], [0, 10000], [10000, 10000], [0, 10000], [3000, 5000]],
            "ways": [[1, 1, 0, [0, 1]], [2, -1, 0, [2, 1]], [3, 0, 0, [3, 4]]],
        }
        _coords, g, _ = n.build(data)
        self.assertAlmostEqual(n.shortest(g, 0)[2], 211.7, places=1)
        self.assertNotIn(0, n.shortest(g, 2))
        self.assertNotIn(4, n.shortest(g, 0))
        self.assertIn(3, n.shortest(g, 4))

    def test_ratio_of_sums(self):
        rows = [
            {"queries": 3, "distance_m": 100, "traffic_s": 10, "no_traffic_s": 20},
            {"queries": 2, "distance_m": 300, "traffic_s": 90, "no_traffic_s": 60},
        ]
        self.assertEqual(a.stats(rows), {"n": 5, "speed": 14.4, "excess": 25})
        self.assertIsNone(a.stats([]))

    def test_backtest_skips_gaps_and_freezes_training(self):
        rows = [
            {
                "queries": 1,
                "distance_m": 5,
                "traffic_s": 100,
                "no_traffic_s": 100,
                "day": f"2019-06-0{d}",
                "hour": h,
            }
            for d in range(1, 6)
            for h in (1, 2, 4)
        ]
        rows[-2]["traffic_s"] = 200
        scores = a.backtest(rows)
        self.assertEqual(scores["eligible"], 1)
        self.assertEqual(scores["mae_pp"]["hour_of_day"], 100)

    def test_reproducible_atlas(self):
        result = a.summarize(json.loads(n.STREETS.read_text()))
        self.assertEqual(
            json.loads(json.dumps(result)),
            json.loads(Path("reference/analysis.json").read_text()),
        )
        self.assertEqual(result["baseline"]["eligible"], 655)
        self.assertEqual(result["overall"]["n"], 137592)
        self.assertEqual(result["rankings"][18][0], "gir")
        self.assertTrue(all(set(r) <= set(n.PILOT) for r in result["rankings"]))
        for h, r in enumerate(result["rankings"]):
            self.assertTrue(all(result["sites"][s][h]["n"] >= 30 for s in r))
        self.assertEqual(len(result["network"]["sites"]), 4)
        self.assertEqual(result["network"]["junctions"], 705)
        self.assertNotEqual(
            result["network"]["sites"]["god"]["to_m"]["gir"],
            result["network"]["sites"]["gir"]["to_m"]["god"],
        )
