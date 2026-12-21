"""Проверка локальных реестров, включая отрицательные контроли."""

import copy
import unittest

import audit_lit


class Registry(unittest.TestCase):
    def test_merge(self):
        rows = audit_lit.catalog()
        key = {r["id"]: r["work"] for r in rows}
        self.assertEqual(len(rows), 284)
        self.assertEqual(key["781:X2"], key["style:Y"])
        self.assertEqual(key["781:V04"], key["782:E026.1"])
        self.assertEqual(key["782:A002.1"], key["782:H012.1"])
        self.assertEqual(key["style:T"], key["window:A"])
        self.assertEqual(key["style:T"], key["roof:A"])
        self.assertEqual(len(set(key.values())), 279)
        rows[0]["url"] = rows[1]["url"]
        with self.assertRaises(ValueError):
            audit_lit.validate(rows)

    def test_coverage(self):
        rows = audit_lit.hypotheses()
        self.assertEqual(len(rows), 105)
        self.assertEqual(set(r["axis"] for r in rows), set(audit_lit.AXES.values()))
        corrupted = copy.deepcopy(rows)
        corrupted[-1]["prediction"] = rows[3]["prediction"]
        with self.assertRaises(ValueError):
            audit_lit.check_predictions(corrupted)

    def test_direct(self):
        profiles = audit_lit.directions()
        self.assertEqual([r["id"] for r in profiles], "9 10 11 13 15 16 17".split())
        self.assertEqual(profiles[0]["direct"], "1,2,3,4")
        self.assertEqual(profiles[-2]["direct"], "5")


if __name__ == "__main__":
    unittest.main()
