import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from klenodi.cli import main


def _response(operation, data, retrieved_at="2026-12-27T12:00:00Z"):
    return {"contractVersion": "1.0", "plugin": {"name": "brapi"}, "operation": operation,
            "retrievedAt": retrieved_at, "data": data}


def _holding(holding_id, ticker, account, *, country="BR", currency="BRL"):
    return {
        "id": holding_id, "asset_type_id": "stock", "label": ticker, "account_id": account,
        "identifiers": {"ticker": ticker}, "jurisdiction": {"country": country},
        "market_value": {"amount": 50, "currency": currency}, "quantity": 1,
    }


class QuartoDividendCalendarTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.portfolio_path = self.root / "portfolio.json"
        self.snapshots_path = self.root / "snapshots.jsonl"
        self.snapshots_path.touch()
        self.out = self.root / "out" / "dashboard.html"

    def render(self, paths, *, output=None):
        portfolio = json.loads(Path("data-sample/portfolio.json").read_text())
        portfolio["holdings"] = [
            _holding("br-a", "AAAA3", "local-a"),
            _holding("br-b", "BBBB11", "local-b"),
            _holding("us-a", "CCCC4", "foreign", country="US", currency="USD"),
        ]
        portfolio["extensions"] = {"rikdom_report": {"dividend_calendar_paths": paths}}
        self.portfolio_path.write_text(json.dumps(portfolio))
        with patch.dict("os.environ", {"KLENODI_DISABLE_QUARTO": "1"}), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as errors:
            status = main([
                "viz", "--portfolio", str(self.portfolio_path), "--snapshots", str(self.snapshots_path),
                "--out", str(output or self.out),
            ])
        return status, errors.getvalue()

    def test_saved_connector_files_keep_market_dates_separate_and_respect_holding_scope(self):
        event = {
            "label": "DIVIDENDO", "verified": True, "paymentDate": "2027-03-22T00:00:00-03:00",
            "lastDatePrior": "2026-12-21T00:00:00-03:00", "exDate": None,
            "paymentDateIsDeadline": True,
        }
        stocks = _response("dividends", {"results": [
            {"symbol": "AAAA3", "data": {"cashDividends": [event, dict(event, verified=False)]}},
            {"symbol": "CCCC4", "data": {"cashDividends": [event]}},
        ]})
        funds = _response("fii-dividends", {"dividends": [
            dict(event, label="RENDIMENTO", symbol="BBBB11", paymentDate="2027-01-15 00:00:00+00"),
            dict(event, label="AMORTIZAÇÃO", symbol="BBBB11"),
        ]})
        (self.root / "stocks.json").write_text(json.dumps(stocks))
        (self.root / "duplicate.json").write_text(json.dumps(dict(stocks, retrievedAt="2026-12-28T12:00:00Z")))
        (self.root / "funds.json").write_text(json.dumps(funds))
        (self.root / "broken.json").write_text("{")
        (self.root / "unknown-version.json").write_text(json.dumps(dict(funds, contractVersion="2.0")))
        status, error = self.render(["stocks.json", "duplicate.json", "funds.json", "broken.json", "unknown-version.json"])
        self.assertEqual(status, 0, error)
        payload = json.loads((self.out.parent / "quarto-input.json").read_text())
        section = payload["sections"]["dividend_calendar"]
        self.assertEqual(section["inputs_with_issues"], 2)
        self.assertEqual([row["symbol"] for row in section["rows"]], ["BBBB11", "AAAA3"])
        self.assertEqual(section["rows"][1], {
            "symbol": "AAAA3", "label": "DIVIDENDO", "payment_date": "2027-03-22",
            "last_with_rights": "2026-12-21", "ex_date": None, "payment_deadline": True,
            "retrieved_at": "2026-12-28T12:00:00+00:00",
        })
        accounts = {view["value"]: view["sections"]["dividend_calendar"]["rows"]
                    for view in payload["report_views"] if view["dimension"] == "account_id"}
        self.assertEqual([row["symbol"] for row in accounts["local-a"]], ["AAAA3"])
        self.assertEqual(accounts["foreign"], [])
        self.assertFalse(any(row.get("date") == "2027-03-22" for row in payload["sections"]["income"]["events"]))

    def test_custom_output_cannot_replace_a_selected_calendar_file(self):
        selected = self.root / "saved-response.json"
        selected.write_text("malformed source bytes")
        status, errors = self.render([str(selected)], output=selected)
        self.assertEqual(status, 1)
        self.assertIn("would overwrite input", errors)
        self.assertEqual(selected.read_text(), "malformed source bytes")
        self.assertFalse((self.root / "report-data.js").exists())
