import csv
import os
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src import collect as c, feeds, labels, profile


class Collection(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.db = c.connect(self.path/"db.sqlite")
        self.addCleanup(self.db.close)
        self.f = self.path/"input.csv"

    def log(self, bits="0110", source="manual"):
        lines = [",".join(labels.FIELDS)] + [
            f"2025-02-01T17:{5*i:02}:00+05:30,gir,east,v1,{v},open,ordinary,{source}"
            for i,v in enumerate(bits)]
        self.f.write_text("\n".join(lines))

    def test_init_twice(self):
        for _ in range(2):
            with self.db:
                c.load_reference(self.db)
        peak = self.db.execute("SELECT * FROM hourly_profile ORDER BY excess_pct DESC LIMIT 1").fetchone()
        self.assertEqual(peak, (18,6413,17.77,33.43))
        self.assertEqual(self.db.execute("SELECT count(DISTINCT day) FROM city_hour").fetchone()[0],143)
        self.assertEqual(self.db.execute("SELECT count(DISTINCT location) FROM surveys WHERE check_total='mismatch'").fetchone()[0],4)
        self.assertEqual(profile.render(),Path("assets/profile.svg").read_text(encoding="utf8"))

    def test_updates_partial_window_without_rewriting_input(self):
        self.log("011")
        c.add_file(self.db,self.f)
        c.export(self.db,self.path)
        self.assertTrue((self.path/"labelled.csv").read_text().splitlines()[1].endswith(",unknown"))
        self.log()
        c.add_file(self.db,self.f)
        c.add_file(self.db,self.f)
        c.export(self.db,self.path)
        with (self.path/"labelled.csv").open() as f:
            self.assertEqual([r["new_queue_15m"] for r in csv.DictReader(f)],["1","ineligible","ineligible","unknown"])

    def test_no_synthetic_field_data(self):
        self.log(source="synthetic")
        with self.assertRaises(ValueError):
            c.add_file(self.db,self.f)

    def test_atomic_conflict(self):
        self.log("0")
        with self.db:
            c.add_file(self.db,self.f)
        self.log("11")
        header,conflict,valid = self.f.read_text().splitlines()
        self.f.write_text("\n".join([header, valid, conflict]))
        with self.assertRaises(ValueError), self.db:
            c.add_file(self.db,self.f)
        self.assertEqual(self.db.execute("SELECT count(*) FROM observations").fetchone()[0],1)

    def test_no_future_or_delayed_context(self):
        self.f.write_text(",".join(c.CONTEXT)+"\n"+
            "a,ben,parking,2025-01-01T17:00:00+05:30,2025-01-01T17:10:00+05:30,2025-01-01T18:00:00+05:30,verified,log-1\n"+
            "b,ben,parking,2025-01-01T17:00:00+05:30,2025-01-01T17:00:00+05:30,2025-01-01T18:00:00+05:30,unverified,log-2")
        with patch("src.collect.now",return_value="2025-01-01T17:15:00+05:30"):
            c.add_file(self.db,self.f,True)
        for hm, count in [("17:05",0),("17:11",0),("17:15",1),("18:00",0)]:
            self.assertEqual(len(c.active(self.db,"2025-01-01T"+hm+":00+05:30")),count)

    @patch("src.feeds.fetch")
    def test_weather_validation(self, fetch):
        current = datetime.now(feeds.IST).replace(tzinfo=None, microsecond=0)
        fetch.return_value = {"utc_offset_seconds":19800,"current_units":{"temperature_2m":"°C","precipitation":"mm"},
            "latitude":25.31,"longitude":83.01,"current":{"time":current.isoformat(),"temperature_2m":25,
            "precipitation":0,"interval":900}}
        for _ in range(2):
            c.snapshot(self.db,"weather")
        self.assertEqual(self.db.execute("SELECT count(*) FROM weather").fetchone()[0],1)
        fetch.return_value["current"]["time"]=(current-timedelta(days=2)).isoformat()
        with self.assertRaises(ValueError):
            feeds.weather()

    @patch("src.feeds.fetch")
    def test_reject_partial_osm(self, fetch):
        fetch.return_value={"remark":"timeout","elements":[{}]}
        with self.assertRaises(ValueError):
            feeds.roads()

    @patch.dict(os.environ,{},clear=True)
    @patch("src.feeds.fetch")
    def test_preview_no_credentials_no_request(self, fetch):
        with self.assertRaises(ValueError):
            feeds.preview("gir")
        fetch.assert_not_called()

    @patch.dict(os.environ,{"TOMTOM_API_KEY":"fixture"})
    @patch("src.feeds.fetch")
    def test_preview_preserves_closure(self,fetch):
        fetch.return_value={"flowSegmentData":dict(roadClosure=True,currentSpeed=0,freeFlowSpeed=29,confidence=0.6)}
        result=feeds.preview("gir")
        self.assertTrue(result['closed'])
        self.assertNotIn("fixture",str(result))
        self.assertEqual(fetch.call_count,1)
        self.assertEqual(fetch.call_args.kwargs['attempts'],1)
