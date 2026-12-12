# -*- coding: utf-8 -*-
"""5月アフリカ周遊（Issue #215）の日程・区間・予算の整合"""
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import build_may_plan as mp  # noqa: E402
import fermi_budget  # noqa: E402


class MayPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = mp.load()

    def test_validate_has_no_errors(self):
        self.assertEqual(mp.validate(self.data), [])

    def test_each_plan_is_34_days_and_arrives_cpt_jun4(self):
        for p in ("A", "B"):
            rows = [r for r in self.data["schedule"] if r["案"] == p]
            self.assertEqual(sum(r["days"] for r in rows), 34)
            cpt = [r for r in rows if r["区間"] == "ケープタウン到着"][0]
            self.assertEqual(cpt["start"], date(2027, 6, 4))

    def test_country_days(self):
        want = {"モーリシャス": 3, "マダガスカル": 9, "ジンバブエ・ザンビア": 4, "ボツワナ": 9, "レソト": 5, "準備・予備": 2}
        for p in ("A", "B"):
            got = {r["区間"]: r["days"] for r in self.data["schedule"] if r["案"] == p}
            for k, v in want.items():
                self.assertEqual(got[k], v, (p, k))

    def test_lesotho_order(self):
        order = lambda p: [r["区間"] for r in sorted((r for r in self.data["schedule"] if r["案"] == p), key=lambda r: int(r["順"]))]
        self.assertLess(order("A").index("ボツワナ"), order("A").index("レソト"))
        self.assertLess(order("B").index("レソト"), order("B").index("ジンバブエ・ザンビア"))

    def test_flight_counts_after_tnr(self):
        self.assertEqual(mp.flights_after_tnr(self.data, "A"), 6)
        self.assertEqual(mp.flights_after_tnr(self.data, "B1"), 5)
        self.assertEqual(mp.flights_after_tnr(self.data, "B2"), 4)

    def test_no_flights_between_zw_zm_bw(self):
        towns = {"VFT", "LIV", "KAZ", "KAS", "ESA", "NAT", "GWE"}
        for x in self.data["legs"]:
            if x["出発"] in towns or x["到着"] in towns:
                self.assertEqual(x["区分"], "陸路", x)

    def test_old_legs_not_reused(self):
        pairs = {(x["出発"], x["到着"]) for x in self.data["legs"]}
        for old in [("TNR", "MRU"), ("MRU", "JNB"), ("VFA", "CPT"), ("VFA", "LVI")]:
            self.assertNotIn(old, pairs)

    def test_legs_are_continuous_and_round_trips_split(self):
        for v in ("A", "B1", "B2", "B3"):
            seq = mp.legs_for(self.data, v)
            for a, b in zip(seq, seq[1:]):
                self.assertEqual(a["到着"], b["出発"], (v, a, b))
        pairs = {(x["出発"], x["到着"]) for x in self.data["legs"]}
        for back in [("AND", "TNR"), ("MOQ", "TNR"), ("SEM", "MSU"), ("VFA", "VFT")]:
            self.assertIn(back, pairs)

    def test_old_flight_amounts_are_not_in_current_budget(self):
        import csv
        with (REPO / "data" / "expenses.csv").open(encoding="utf-8", newline="") as f:
            rows = {r["id"]: r for r in csv.DictReader(f)}
        for i in ("AF-02", "AF-17", "AF-21", "AF-29"):
            self.assertEqual([rows[i][s + "_local"] for s in ("low", "std", "high")], ["", "", ""], i)
            for old in ("往復航空券", "MRU→JNB", "モーリシャス→ヨハネスブルグ", "ビクトリアフォールズ→ケープタウン"):
                self.assertNotIn(old, rows[i]["item"], i)
        budget = (REPO / "docs" / "02-budget.md").read_text(encoding="utf-8")
        self.assertIn("60万円に収まるかは判定しない", budget)

    def test_fermi_nights_and_days(self):
        e = fermi_budget.read_assumptions(REPO)
        self.assertEqual(sum(x["quantity"] for x in e if x["unit"] == "泊"), 33)
        self.assertEqual(sum(x["quantity"] for x in e if x["id"] == "AF-11"), 34)
        nights = {}
        for x in e:
            if x["unit"] == "泊":
                nights[x["country"]] = nights.get(x["country"], 0) + x["quantity"]
        self.assertEqual(nights["レソト"], 5)
        self.assertEqual(nights["ボツワナ"], 9)
        self.assertEqual(nights["マダガスカル"], 9)

    def test_page_is_current_and_offline_until_click(self):
        r = subprocess.run([sys.executable, str(REPO / "scripts" / "build_may_plan.py"), "--check"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr)
        t = (REPO / "maps" / "may-2027-plan.html").read_text(encoding="utf-8")
        self.assertNotRegex(t, r"<img|<script[^>]*\ssrc=|fetch\(")
        self.assertLess(t.index('id="schedule"'), t.index('id="map"'))


if __name__ == "__main__":
    unittest.main()
