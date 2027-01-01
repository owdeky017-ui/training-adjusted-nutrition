"""Independent partition checks. Run with python -B -S check_holdout.py."""
import csv
import json
import re
import unittest
from itertools import combinations

import split as s


class Holdout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {r["sample_id"]: r for r in s.read_rows("answers.csv")}
        cls.aliases = {s.normal(a["wording"]): a["food_key"] for a in s.read_rows("aliases.csv")}
        with (s.HERE / "membership.csv").open(newline="", encoding="utf-8") as src:
            records = list(csv.reader(src))[1:]
        cls.mapping = {i: (g, k) for i, g, k in records}
        if len(records) != 400 or cls.rows.keys() != cls.mapping.keys():
            raise ValueError("Check missing or repeated IDs")

    def test_pairwise_separation(self):
        def evidence(split):
            keys = set()
            for i, (g, k) in self.mapping.items():
                if k != split:
                    continue
                row = self.rows[i]
                keys.update(re.findall(r"usda_[a-z]+@[-0-9]+:\d+", " ".join(row.values())))
                keys.add(g)
                keys.add(row["family_note"].split(" / ")[0])
                keys.add("raw/" + row["raw_text"].lower())
            return keys
        for a, b in combinations(s.SETS, 2):
            self.assertFalse(evidence(a) & evidence(b))

    def test_known_links(self):
        for ids in [("F0041", "F0042"), ("F0093", "F0094", "F0095"),
                    ("F0342", "F0347", "F0348", "F0355"), ("F0241", "F0242", "F0315"),
                    ("F0364", "F0365")]:
            self.assertEqual(len({self.mapping[i] for i in ids}), 1)

    def test_broken_links_rejected(self):
        for sid in ("F0042", "F0094", "F0242", "F0355"):
            split = self.mapping[sid][1]
            bad = dict(self.mapping)
            bad[sid] = ("isolated", next(k for k in s.SETS if k != split))
            with self.assertRaisesRegex(ValueError, "leakage"):
                s.audit(self.rows, bad, self.aliases)

    def test_transitive_and_normalised(self):
        a = dict(self.rows["F0041"])
        b = dict(self.rows["F0042"])
        c = dict(self.rows["F0001"], raw_text="  " + b["raw_text"].swapcase() + "!!")
        self.assertEqual(len(s.components({"A": a, "B": b, "C": c}, {})), 1)

    def test_reorder_and_coverage(self):
        rows = dict(reversed(list(self.rows.items())))
        self.assertEqual(s.allocate(rows, s.components(rows, self.aliases)), self.mapping)
        for k in s.SETS:
            part = [r for i, r in rows.items() if self.mapping[i][1] == k]
            for field in s.FIELDS[:3]:
                self.assertEqual({r[field] for r in part}, {r[field] for r in rows.values()})

    def test_panel_drift_rejected(self):
        lock = json.loads((s.HERE / "freeze.json").read_text())
        lock["panel"]["answers.csv"] = "bad"
        with self.assertRaisesRegex(ValueError, "panel changed"):
            s.verify_inputs(lock, False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
