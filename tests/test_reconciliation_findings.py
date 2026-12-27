from __future__ import annotations

import unittest

from klenodi.aggregate import aggregate_portfolio
from klenodi.reconciliation import Finding, Severity, record_finding


class ReconciliationCodesTests(unittest.TestCase):
    def test_finding_to_dict_omits_empty_fields(self) -> None:
        findings: list[Finding] = []
        record_finding(findings, "RECON_CASH_DRIFT", "msg")
        self.assertEqual(len(findings), 1)
        self.assertEqual(
            findings[0].to_dict(),
            {"code": "RECON_CASH_DRIFT", "severity": "warning", "message": "msg"},
        )

    def test_record_finding_copies_mutable_observed_expected_values(self) -> None:
        findings: list[Finding] = []
        observed = {"nested": {"value": 1}}
        expected = {"nested": {"value": 2}}
        record_finding(
            findings,
            "RECON_CASH_DRIFT",
            "msg",
            observed=observed,
            expected=expected,
        )

        observed["nested"]["value"] = 99
        expected["nested"]["value"] = 100
        as_dict = findings[0].to_dict()
        as_dict["observed"]["nested"]["value"] = 101
        as_dict["expected"]["nested"]["value"] = 102

        self.assertEqual(findings[0].observed, {"nested": {"value": 1}})
        self.assertEqual(findings[0].expected, {"nested": {"value": 2}})

    def test_record_finding_no_op_when_target_is_none(self) -> None:
        record_finding(None, "RECON_CASH_DRIFT", "msg")  # must not raise


class AggregateFindingsShimTests(unittest.TestCase):
    def _stocks_catalog(self) -> list[dict]:
        return [
            {"id": "stock", "asset_class": "stocks"},
            {"id": "cash", "asset_class": "cash_equivalents"},
        ]

    def test_findings_empty_for_clean_portfolio(self) -> None:
        portfolio = {
            "settings": {"base_currency": "BRL"},
            "asset_type_catalog": self._stocks_catalog(),
            "holdings": [
                {
                    "id": "h-1",
                    "asset_type_id": "stock",
                    "market_value": {"amount": 100.0, "currency": "BRL"},
                }
            ],
        }
        result = aggregate_portfolio(portfolio)
        self.assertEqual(result.warnings, [])
        self.assertEqual(result.findings, [])

    def test_missing_fx_emits_recon_fx_missing(self) -> None:
        portfolio = {
            "settings": {"base_currency": "BRL"},
            "asset_type_catalog": self._stocks_catalog(),
            "holdings": [
                {
                    "id": "h-us",
                    "asset_type_id": "stock",
                    "market_value": {"amount": 100.0, "currency": "USD"},
                }
            ],
        }
        result = aggregate_portfolio(portfolio)
        codes = [f.code for f in result.findings]
        self.assertIn("RECON_FX_MISSING", codes)
        self.assertEqual(len(result.findings), len(result.warnings))
        finding = next(f for f in result.findings if f.code == "RECON_FX_MISSING")
        self.assertEqual(finding.scope, "holding")
        self.assertEqual(finding.refs.get("holding_id"), "h-us")
        self.assertEqual(finding.severity, Severity.WARNING)

    def test_missing_fx_strict_finding_is_error(self) -> None:
        portfolio = {
            "settings": {"base_currency": "BRL"},
            "asset_type_catalog": self._stocks_catalog(),
            "holdings": [
                {
                    "id": "h-us",
                    "asset_type_id": "stock",
                    "market_value": {"amount": 100.0, "currency": "USD"},
                }
            ],
        }
        result = aggregate_portfolio(portfolio, strict=True)
        finding = next(f for f in result.findings if f.code == "RECON_FX_MISSING")
        self.assertTrue(result.errors)
        self.assertEqual(finding.scope, "holding")
        self.assertEqual(finding.severity, Severity.ERROR)

if __name__ == "__main__":
    unittest.main()
