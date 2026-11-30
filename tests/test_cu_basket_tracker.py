import unittest

from cu_basket_tracker import append_quantity_snapshot


class CUBasketTrackerTests(unittest.TestCase):
    def test_compares_quantity_changes_without_weight_or_flow_claims(self):
        history, first = append_quantity_snapshot([], "2026-11-30", [
            {"code": "A", "name": "Alpha", "quantity": 10},
            {"code": "B", "name": "Beta", "quantity": 5},
        ])
        self.assertEqual(first["change_count"], 0)
        history, second = append_quantity_snapshot(history, "2026-12-01", [
            {"code": "A", "name": "Alpha", "quantity": 12},
            {"code": "C", "name": "Gamma", "quantity": 3},
        ])
        changes = {x["code"]: x for x in second["changes"]}
        self.assertEqual(changes["A"]["change"], "수량증가")
        self.assertEqual(changes["A"]["quantity_delta"], 2)
        self.assertEqual(changes["B"]["change"], "제외")
        self.assertEqual(changes["C"]["change"], "편입")
        self.assertIn("비중·자금유입", second["interpretation"])

    def test_same_date_refresh_replaces_snapshot_without_self_comparison(self):
        history, _ = append_quantity_snapshot([], "2026-12-01", [
            {"code": "A", "quantity": 1},
        ])
        history, result = append_quantity_snapshot(history, "2026-12-01", [
            {"code": "A", "quantity": 2},
        ])
        self.assertEqual(len(history), 1)
        self.assertEqual(result["compared_to"], None)
        self.assertEqual(result["change_count"], 0)

    def test_history_is_bounded(self):
        history = []
        for day in range(1, 5):
            history, _ = append_quantity_snapshot(
                history, f"2026-12-0{day}", [{"code": "A", "quantity": day}],
                max_snapshots=2,
            )
        self.assertEqual([x["as_of"] for x in history], ["2026-12-03", "2026-12-04"])


if __name__ == "__main__":
    unittest.main()
