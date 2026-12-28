from __future__ import annotations

import unittest

from klenodi.aggregate import AggregateResult
from klenodi.snapshot import snapshot_from_aggregate


class SnapshotFxLockTests(unittest.TestCase):
    def test_snapshot_emits_by_account_when_present(self) -> None:
        result = AggregateResult(
            base_currency="BRL",
            total_value_base=300.0,
            by_asset_class={"stocks": 200.0, "cash_equivalents": 100.0},
            warnings=[],
            by_account={"br-taxable-main": 200.0, "br-pgbl": 100.0},
        )

        snapshot = snapshot_from_aggregate(result, timestamp="2026-05-01T00:00:00Z")

        self.assertEqual(
            snapshot["totals"]["by_account"],
            {"br-taxable-main": 200.0, "br-pgbl": 100.0},
        )

    def test_snapshot_omits_by_account_when_empty(self) -> None:
        result = AggregateResult(
            base_currency="BRL",
            total_value_base=0.0,
            by_asset_class={},
            warnings=[],
        )

        snapshot = snapshot_from_aggregate(result, timestamp="2026-05-01T00:00:00Z")

        self.assertNotIn("by_account", snapshot["totals"])


if __name__ == "__main__":
    unittest.main()
