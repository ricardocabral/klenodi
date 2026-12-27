from __future__ import annotations

import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from klenodi.income import build_income_report
from klenodi.plugin_engine.pipeline import run_import_pipeline


NATIVE_ACTIVITIES = Path("plugins/wealthfolio_activity_csv/fixtures/native-activities/input.csv")


class WealthfolioActivityCsvPluginTests(unittest.TestCase):
    def test_native_status_and_cash_direction_survive_import_and_income_report(self) -> None:
        payload = run_import_pipeline(
            plugin_name="wealthfolio_activity_csv", plugins_dir="plugins", input_path=NATIVE_ACTIVITIES,
        )
        activities = {row["id"]: row for row in payload["activities"]}
        self.assertEqual(len(activities), 8)
        for name, status, amount in (
            ("buy", "posted", 40), ("dividend", "posted", 85),
            ("draft", "pending", 200), ("pending", "pending", 250),
            ("void", "cancelled", 300), ("withdrawal", "posted", 100),
            ("tax", "posted", 3), ("refund", "posted", 2),
        ):
            with self.subTest(name=name):
                activity = activities[f"wealthfolio-csv-example-{name}"]
                self.assertEqual(activity["status"], status)
                self.assertEqual(activity["money"], {"amount": amount, "currency": "USD"})

        buy = activities["wealthfolio-csv-example-buy"]
        self.assertEqual(buy["instrument"]["ticker"], "TEST")
        self.assertNotIn("instrument", activities["wealthfolio-csv-example-withdrawal"])
        self.assertEqual(buy["fees"], {"amount": 2, "currency": "USD"})
        self.assertEqual(buy["metadata"]["wealthfolio_reported_amount"], 42)
        self.assertEqual(activities["wealthfolio-csv-example-withdrawal"]["fees"]["amount"], 2)
        self.assertEqual(activities["wealthfolio-csv-example-tax"]["event_type"], "tax_withheld")
        self.assertEqual(activities["wealthfolio-csv-example-refund"]["event_type"], "reimbursement")
        dividend = activities["wealthfolio-csv-example-dividend"]
        self.assertEqual(dividend["metadata"]["rikdom_income"]["amount_basis"], "net")
        self.assertEqual(dividend["withholding_tax"], {"amount": 15, "currency": "USD"})
        income = build_income_report({"activities": payload["activities"]})
        self.assertEqual(len(income["events"]), 1)
        self.assertEqual(income["monthly"][0]["net"]["total"], 85)

    def test_native_file_rejects_blank_or_unknown_status(self) -> None:
        for unknown in ("", "UNKNOWN"):
            with self.subTest(unknown=unknown), TemporaryDirectory() as tmp:
                path = Path(tmp) / "native.csv"
                path.write_text(NATIVE_ACTIVITIES.read_text().replace(",DRAFT,", f",{unknown},"), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "invalid native activity status"):
                    run_import_pipeline(
                        plugin_name="wealthfolio_activity_csv", plugins_dir="plugins", input_path=path,
                    )

    def test_native_rows_reject_missing_or_ambiguous_cash_evidence(self) -> None:
        with NATIVE_ACTIVITIES.open(newline="", encoding="utf-8") as source:
            row = next(csv.DictReader(source))
        cases = (
            ({"amount": ""}, "requires an explicit amount"),
            ({"instrumentType": "OPTION"}, "unsupported derivative"),
            ({"assetContractMultiplier": "100"}, "unsupported derivative"),
            ({"activityType": "TRANSFER_OUT"}, "asset-linked transfer"),
            ({"activityType": "SELL", "amount": "42"}, "trade cash that cannot be reconciled"),
        )
        for fields, error in cases:
            with self.subTest(fields=fields), TemporaryDirectory() as tmp:
                path = Path(tmp) / "native.csv"
                with path.open("w", newline="", encoding="utf-8") as destination:
                    writer = csv.DictWriter(destination, fieldnames=list(row))
                    writer.writeheader()
                    writer.writerow({**row, **fields})
                with self.assertRaisesRegex(ValueError, error):
                    run_import_pipeline("wealthfolio_activity_csv", "plugins", path)

    def test_legacy_csv_with_extra_status_column_keeps_signed_amount_and_draft_flag(self) -> None:
        csv = (
            "id,date,symbol,activity_type,amount,currency,status,is_draft\n"
            "legacy,2026-04-15,TEST,BUY,42,USD,POSTED,true\n"
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.csv"
            path.write_text(csv, encoding="utf-8")
            payload = run_import_pipeline(
                plugin_name="wealthfolio_activity_csv", plugins_dir="plugins", input_path=path,
            )
        self.assertEqual(payload["activities"][0]["status"], "pending")
        self.assertEqual(payload["activities"][0]["money"]["amount"], 42)

    def test_plugin_maps_activity_csv_rows(self) -> None:
        payload = run_import_pipeline(
            plugin_name="wealthfolio_activity_csv",
            plugins_dir="plugins",
            input_path="tests/fixtures/wealthfolio_activities_sample.csv",
        )

        self.assertEqual(payload["provider"], "wealthfolio_activity_csv")
        ids = {a["id"] for a in payload["activities"]}
        self.assertEqual(
            ids,
            {
                "wealthfolio-csv-wf-csv-buy-1",
                "wealthfolio-csv-wf-csv-div-1",
                "wealthfolio-csv-wf-csv-dep-1",
                "wealthfolio-csv-wf-csv-tax-1",
                "wealthfolio-csv-wf-csv-draft-1",
            },
        )

        buy = next(a for a in payload["activities"] if a["id"] == "wealthfolio-csv-wf-csv-buy-1")
        self.assertEqual(buy["event_type"], "buy")
        self.assertEqual(buy["effective_at"], "2026-04-10T15:30:00Z")
        self.assertEqual(buy["money"], {"amount": -1705.0, "currency": "USD"})
        self.assertEqual(buy["fees"], {"amount": 1.5, "currency": "USD"})
        self.assertEqual(buy["instrument"]["ticker"], "AAPL")

        div = next(a for a in payload["activities"] if a["id"] == "wealthfolio-csv-wf-csv-div-1")
        self.assertEqual(div["event_type"], "dividend")
        self.assertEqual(div["money"], {"amount": 12.4, "currency": "USD"})

        deposit = next(
            a for a in payload["activities"] if a["id"] == "wealthfolio-csv-wf-csv-dep-1"
        )
        self.assertEqual(deposit["event_type"], "transfer_in")
        self.assertEqual(deposit["money"], {"amount": 5000.0, "currency": "USD"})

        tax = next(a for a in payload["activities"] if a["id"] == "wealthfolio-csv-wf-csv-tax-1")
        self.assertEqual(tax["event_type"], "tax_withheld")
        self.assertEqual(tax["money"]["amount"], -2.1)

        draft = next(
            a for a in payload["activities"] if a["id"] == "wealthfolio-csv-wf-csv-draft-1"
        )
        self.assertEqual(draft["status"], "pending")

    def test_plugin_supports_semicolon_delimiter_and_eu_decimals(self) -> None:
        csv = (
            "id;date;symbol;activity_type;quantity;unit_price;currency;fee;account_id\n"
            "wf-csv-eu-1;2026-04-10;ASML;BUY;3;750,25;EUR;2,50;account-eu\n"
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "wf.csv"
            path.write_text(csv, encoding="utf-8")
            payload = run_import_pipeline(
                plugin_name="wealthfolio_activity_csv",
                plugins_dir="plugins",
                input_path=str(path),
            )
        activity = payload["activities"][0]
        self.assertEqual(activity["money"], {"amount": -2250.75, "currency": "EUR"})
        self.assertEqual(activity["fees"], {"amount": 2.5, "currency": "EUR"})

    def test_plugin_rejects_missing_currency(self) -> None:
        csv = (
            "id,date,symbol,activity_type,amount\n"
            "wf-bad-1,2026-04-10,AAPL,BUY,-100\n"
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "wf.csv"
            path.write_text(csv, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"missing currency"):
                run_import_pipeline(
                    plugin_name="wealthfolio_activity_csv",
                    plugins_dir="plugins",
                    input_path=str(path),
                )


if __name__ == "__main__":
    unittest.main()
