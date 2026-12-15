import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build
from budget_dashboard import ledger


class DashboardTest(unittest.TestCase):
    def test_seven_month_route(self):
        summary, rows, *_ = build.load_model()
        items = {r["id"]: r for r in ledger(rows)}
        # 8月は、イグアス経由の南米 SA8-6（#198の計算モデル）。旧「ペルー案」（SA8-*）の行は、合計に入れない
        self.assertTrue({"PH-11", "SA86-out", "SA86-return"} <= items.keys())
        self.assertFalse({"SC-08", "PH-12", "AU-01"} & items.keys())
        self.assertFalse([k for k in items if k.startswith("SA8-")])
        self.assertEqual(items["SA86-food"]["amount"], 25000)
        self.assertEqual(items["SA86-stay"]["amount"], 50000)
        self.assertEqual(items["SA86-return"]["amount"], 152000)
        # 8月の南米の基本案A（Issue #214）は、帰国航空券を除いて501,000円
        self.assertEqual(sum(v["amount"] for k, v in items.items() if k.startswith("SA86-") and k != "SA86-return"), 501000)
        for scenario in build.SCENARIOS:
            plan = ledger(rows, scenario)
            # 金額未入力の行（Issue #215 の新ルートの未取得航空券など）は None のまま。0円として足さない
            self.assertTrue(all(r["amount"] is not None for r in plan if not r["id"].startswith("AF-")))
            self.assertEqual(sum(r["amount"] for r in plan if r["amount"] is not None), summary["total"][scenario])
        self.assertIn("2027-08", items["CM-01"]["months"])
        for r in items.values():
            if r["amount"] is None:
                self.assertTrue(all(x is None for x in r["months"].values()))
            else:
                self.assertEqual(sum(r["months"].values()), r["amount"])
