from io import StringIO
import unittest
from src.labels import FIELDS, outcomes, read_rows


def sample(values="0110"):
    return [f"2027-01-01T18:{i*5:02}:00+05:30,gir,inbound,v1,{v},open,ordinary,synthetic" for i,v in enumerate(values)]


def run(rows):
    data = "\n".join([",".join(FIELDS)] + rows)
    return [r["new_queue_15m"] for r in outcomes(read_rows(StringIO(data)))]


class Labels(unittest.TestCase):
    def test_new_queue(self):
        self.assertEqual(run(sample()), ["1", "ineligible", "ineligible", "unknown"])
        self.assertEqual(run(sample("0011"))[0], "1")

    def test_transient(self):
        self.assertEqual(run(sample("0101"))[0], "0")

    def test_missing_or_restricted(self):
        rows = sample()
        self.assertEqual(run(rows[:1]+rows[2:])[0], "unknown")
        for attr, val in [("open", "restricted"), ("v1", "v2"), (",1,", ",unknown,")]:
            self.assertEqual(run(rows[:1] + [rows[1].replace(attr,val)] + rows[2:])[0], "unknown")

    def test_invalid(self):
        rows = sample()
        for extra in [rows[0], rows[0].replace("+05:30","+00:00"), rows[0].replace("synthetic","manual"),
                      rows[0].replace("18:00", "18:02"),rows[0].replace(",0,",",9,")]:
            with self.assertRaises(ValueError):
                run(rows + [extra])
