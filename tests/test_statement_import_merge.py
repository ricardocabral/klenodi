from __future__ import annotations

import copy
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from klenodi.plugins import build_import_diff, merge_holdings, plan_holding_merge


class StatementImportMergeTests(unittest.TestCase):
    def holding(self):
        return {
            "id": "h", "asset_type_id": "fund", "label": "Synthetic fund",
            "market_value": {"amount": 120, "currency": "BRL"},
            "as_of": "2026-10-08T23:59:59-03:00",
            "identifiers": {"isin": "SYNTHETIC", "provider_account_id": "test"},
            "instrument_attributes": {"fund_cnpj": "synthetic"},
            "metadata": {"review": {"done": True}},
            "extensions": {"custom": {"audited": True}},
        }

    def plan(self, portfolio, imported):
        before = copy.deepcopy((portfolio, imported))
        plan = plan_holding_merge(
            portfolio["holdings"], imported["holdings"],
            collapse_canonical=True, include_diff=True,
        )
        self.assertEqual((portfolio, imported), before)
        return plan

    def test_partial_refresh_keeps_omitted_instrument_and_audit_fields(self):
        existing = self.holding()
        incoming = {k: existing[k] for k in ("id", "asset_type_id", "label", "as_of")}
        incoming["market_value"] = {"amount": 130, "currency": "BRL"}
        incoming["identifiers"] = {"provider_account_id": "test"}
        portfolio, counts = merge_holdings({"holdings": [copy.deepcopy(existing)]}, {"holdings": [incoming]})
        actual = portfolio["holdings"][0]
        self.assertEqual(actual["market_value"]["amount"], 130)
        self.assertEqual(actual["identifiers"]["isin"], "SYNTHETIC")
        self.assertEqual(actual["instrument_attributes"], existing["instrument_attributes"])
        self.assertEqual(actual["extensions"], existing["extensions"])
        self.assertEqual(counts.updated, 1)
        diff = build_import_diff({"holdings": [existing]}, {"holdings": [incoming]})
        self.assertEqual([c["field"] for c in diff["rows"][0]["changes"]], ["market_value.amount"])

    def test_older_backfill_keeps_current_valuation_even_with_timezone_offsets(self):
        existing = self.holding()
        incoming = copy.deepcopy(existing)
        incoming["as_of"] = "2026-10-09T01:00:00Z"
        incoming["market_value"]["amount"] = 90
        portfolio, counts = merge_holdings({"holdings": [copy.deepcopy(existing)]}, {"holdings": [incoming]})
        self.assertEqual(portfolio["holdings"][0], existing)
        self.assertEqual(counts.skipped, 1)
        self.assertEqual(build_import_diff({"holdings": [existing]}, {"holdings": [incoming]})["rows"][0]["operation"], "noop")

    def test_naive_timestamp_does_not_bypass_older_position_protection(self):
        existing = self.holding()
        incoming = copy.deepcopy(existing)
        incoming.update(as_of="2026-01-01T00:00:00", market_value={"amount": 90, "currency": "BRL"})
        merged, counts = merge_holdings({"holdings": [existing]}, {"holdings": [incoming]})
        self.assertEqual(merged["holdings"][0]["market_value"]["amount"], 120)
        self.assertEqual(counts.skipped, 1)

    def test_partial_valuation_retains_omitted_provisions(self):
        existing = self.holding()
        existing["valuation"] = {"net_value": {"amount": 118, "currency": "BRL"}, "tax_provisions": [{"tax_type": "IR", "money": {"amount": 2, "currency": "BRL"}}]}
        incoming = copy.deepcopy(existing)
        incoming["valuation"] = {"unit_price": {"amount": 10, "currency": "BRL"}}
        merged, _ = merge_holdings({"holdings": [existing]}, {"holdings": [incoming]})
        self.assertEqual(merged["holdings"][0]["valuation"]["net_value"]["amount"], 118)
        self.assertEqual(merged["holdings"][0]["valuation"]["tax_provisions"], existing["valuation"]["tax_provisions"])

    def test_same_batch_canonical_keeps_newer_position_and_stable_id(self):
        first = self.holding()
        first.update(account_id="synthetic-account")
        first["metadata"]["canonical_key"] = "synthetic:fund:alpha"
        older = copy.deepcopy(first)
        older.update(id="source-alias", as_of="2026-10-09T01:00:00Z")
        older["market_value"]["amount"] = 90
        portfolio = {"holdings": []}
        imported = {"holdings": [first, older]}
        plan = self.plan(portfolio, imported)
        self.assertEqual((plan.counts.inserted, plan.counts.collapsed), (1, 1))
        self.assertEqual(len(plan.holdings), 1)
        actual = plan.holdings[0]
        self.assertEqual(actual["id"], "h")
        self.assertEqual(actual["as_of"], "2026-10-08T23:59:59-03:00")
        self.assertEqual(actual["market_value"]["amount"], 120)
        self.assertEqual(actual["metadata"]["collapsed_from"], ["source-alias"])

        self.assertEqual([row["operation"] for row in plan.rows], ["create", "update"])
        self.assertEqual(plan.rows[1]["collapsed_into_id"], "h")
        self.assertEqual(plan.rows[1]["changes"], [
            {"field": "metadata.collapsed_from", "before": None, "after": ["source-alias"]},
        ])

        self.assertEqual(plan.position_observations, [(first, None), (older, None)])

        repeated = self.plan({"holdings": plan.holdings}, imported)
        self.assertEqual([row["operation"] for row in repeated.rows], ["noop", "noop"])
        self.assertEqual((repeated.counts.skipped, repeated.counts.collapsed), (1, 1))
        self.assertEqual(repeated.holdings, plan.holdings)

    def test_same_batch_compares_alias_against_refreshed_date(self):
        existing = self.holding()
        existing.update(account_id="synthetic-account", as_of="2026-10-01T00:00:00Z")
        existing["metadata"]["canonical_key"] = "synthetic:fund:alpha"
        newer = {k: existing[k] for k in ("id", "asset_type_id", "label")}
        newer.update(as_of="2026-10-10T00:00:00Z", market_value={"amount": 130, "currency": "BRL"})
        alias = copy.deepcopy(existing)
        alias.update(id="source-alias", as_of="2026-10-09T00:00:00Z")
        alias["market_value"]["amount"] = 90
        portfolio = {"holdings": [existing]}
        imported = {"holdings": [newer, alias]}
        plan = self.plan(portfolio, imported)
        self.assertEqual(plan.position_observations, [(newer, existing), (alias, existing)])
        self.assertEqual(plan.rows[1]["changes"], [
            {"field": "metadata.collapsed_from", "before": None, "after": ["source-alias"]},
        ])
        self.assertEqual((plan.counts.updated, plan.counts.collapsed), (1, 1))
        actual = plan.holdings[0]
        self.assertEqual(actual["market_value"]["amount"], 130)
        self.assertEqual(actual["as_of"], "2026-10-10T00:00:00Z")
        for field in ("identifiers", "instrument_attributes", "extensions"):
            self.assertEqual(actual[field], existing[field])

    def test_same_batch_rechecks_account_candidates_after_id_refresh(self):
        for other_account, alias_account, expected_operation, expected_ids in (
            ("account-a", "account-a", "update", ["h", "other"]),
            ("account-b", "account-a", "create", ["h", "other", "source-alias"]),
            ("account-b", "account-b", "create", ["h", "other", "source-alias"]),
        ):
            with self.subTest(other_account=other_account, alias_account=alias_account):
                existing = self.holding()
                existing.update(account_id="account-a")
                existing["metadata"]["canonical_key"] = "synthetic:fund:alpha"
                other = copy.deepcopy(existing)
                other.update(id="other", account_id=other_account)
                alias = copy.deepcopy(existing)
                alias.update(id="source-alias", account_id=alias_account)
                portfolio = {"holdings": [existing, other]}
                # Default ID matching moves h to account-b before alias matching.
                refresh = {k: existing[k] for k in ("id", "asset_type_id", "label", "market_value", "as_of")}
                refresh["account_id"] = "account-b"
                imported = {"holdings": [refresh, alias]}
                plan = self.plan(portfolio, imported)
                self.assertEqual([row["operation"] for row in plan.rows], ["update", expected_operation])
                if expected_operation == "update":
                    self.assertEqual(plan.rows[1]["collapsed_into_id"], "other")
                    self.assertEqual(plan.position_observations[1], (alias, other))
                else:
                    self.assertNotIn("collapsed_into_id", plan.rows[1])
                    self.assertEqual(plan.position_observations[1], (alias, None))
                self.assertEqual([h["id"] for h in plan.holdings], expected_ids)
                self.assertEqual(plan.holdings[0]["account_id"], "account-b")

    def test_same_batch_leaves_incomplete_or_distinct_identity_separate(self):
        for field, value in (
            ("account_id", None), ("account_id", ""), ("account_id", "   "),
            ("account_id", "other-account"), ("metadata", {}),
            ("metadata", {"canonical_key": "other-key"}),
        ):
            for changed_row in (0, 1):
                with self.subTest(field=field, value=value, changed_row=changed_row):
                    first = self.holding()
                    first.update(account_id="synthetic-account")
                    first["metadata"]["canonical_key"] = "synthetic:fund:alpha"
                    alias = copy.deepcopy(first)
                    alias["id"] = "source-alias"
                    rows = [first, alias]
                    if value is None:
                        rows[changed_row].pop(field)
                    else:
                        rows[changed_row][field] = value
                    imported = {"holdings": rows}
                    plan = self.plan({"holdings": []}, imported)
                    self.assertEqual([row["operation"] for row in plan.rows], ["create", "create"])
                    self.assertEqual([h["id"] for h in plan.holdings], ["h", "source-alias"])
                    self.assertEqual(plan.counts.collapsed, 0)

    def test_preview_only_ignores_run_fields_in_holding_provenance(self):
        existing = self.holding()
        existing["extensions"]["custom"]["ingested_at"] = "before"
        incoming = {
            "id": existing["id"],
            "provenance": {"import_run_id": "new-run"},
            "extensions": {"custom": {"ingested_at": "after"}},
        }
        plan = self.plan({"holdings": [existing]}, {"holdings": [incoming]})
        self.assertEqual(plan.holdings[0]["extensions"]["custom"]["ingested_at"], "after")
        self.assertEqual(plan.rows[0]["changes"], [
            {"field": "extensions.custom.ingested_at", "before": "before", "after": "after"},
        ])

    def test_ordered_aliases_and_run_scoped_reimport(self):
        existing = self.holding()
        existing.update(account_id="synthetic-account")
        existing["metadata"]["canonical_key"] = "synthetic:fund:alpha"
        first = {"id": "alias-a", "account_id": existing["account_id"], "metadata": {"canonical_key": "synthetic:fund:alpha"}}
        second = dict(first, id="alias-b")
        first["provenance"] = {"import_run_id": "first", "ingested_at": "2026-10-10T00:00:00Z"}
        imported = {"holdings": [first, second, first]}
        portfolio = {"holdings": [existing]}
        holdings = portfolio["holdings"]
        diff = build_import_diff(portfolio, imported, collapse_canonical=True)
        self.assertEqual([row["operation"] for row in diff["rows"]], ["update", "update", "noop"])
        self.assertEqual(diff["rows"][1]["changes"], [
            {"field": "metadata.collapsed_from", "before": ["alias-a"], "after": ["alias-a", "alias-b"]},
        ])
        merged, counts = merge_holdings(portfolio, imported, collapse_canonical=True)
        self.assertIs(merged, portfolio)
        self.assertIs(merged["holdings"], holdings)
        self.assertEqual([item["from_id"] for item in counts.collapses], ["alias-a", "alias-b", "alias-a"])
        self.assertEqual(holdings[0]["metadata"]["collapsed_from"], ["alias-a", "alias-b"])

        incoming = copy.deepcopy(first)
        incoming["provenance"].update(import_run_id="repeat", ingested_at="2026-10-11T00:00:00Z")
        diff = build_import_diff(merged, {"holdings": [incoming]}, collapse_canonical=True)
        self.assertEqual(diff["rows"], [{"entity_type": "holding", "id": "alias-a", "operation": "noop", "changes": []}])
        _, counts = merge_holdings(merged, {"holdings": [incoming]}, collapse_canonical=True)
        self.assertEqual((counts.updated, counts.skipped, counts.collapsed), (0, 0, 1))
        self.assertEqual(holdings[0]["metadata"]["collapsed_from"], ["alias-a", "alias-b"])
        self.assertEqual(holdings[0]["provenance"]["import_run_id"], "repeat")

        direct = copy.deepcopy(holdings[0])
        direct["provenance"]["import_run_id"] = "next"
        plan = self.plan(merged, {"holdings": [direct]})
        self.assertEqual(plan.rows[0]["operation"], "noop")
        self.assertEqual((plan.counts.skipped, plan.counts.collapsed), (1, 0))
        self.assertEqual(plan.holdings[0]["provenance"]["import_run_id"], "repeat")

    def test_padded_ids_match_without_renaming_stored_ids(self):
        stored = [dict(self.holding(), id=" h "), dict(self.holding(), id="other")]
        portfolio = {"holdings": stored}
        imported = {"holdings": [
            {"id": "h", "label": "First refresh"},
            {"id": " other ", "label": "Second refresh"},
        ]}

        diff = build_import_diff(portfolio, imported)
        self.assertEqual([row["id"] for row in diff["rows"]], ["h", "other"])
        self.assertEqual([row["operation"] for row in diff["rows"]], ["update", "update"])
        self.assertEqual([change["field"] for row in diff["rows"] for change in row["changes"]], ["label", "label"])

        merged, counts = merge_holdings(portfolio, imported)
        self.assertEqual((counts.inserted, counts.updated), (0, 2))
        self.assertEqual([row["id"] for row in merged["holdings"]], [" h ", "other"])
        self.assertEqual([row["label"] for row in merged["holdings"]], ["First refresh", "Second refresh"])
        _, repeated = merge_holdings(merged, imported)
        self.assertEqual((repeated.updated, repeated.skipped), (0, 2))

    def test_duplicate_stored_ids_keep_write_slot_precedence(self):
        first = dict(self.holding(), label="First")
        last = dict(self.holding(), label="Last")
        plan = self.plan({"holdings": [first, last]}, {"holdings": [{"id": "h", "label": "Refreshed"}]})
        self.assertEqual(plan.rows[0]["changes"], [{"field": "label", "before": "Last", "after": "Refreshed"}])
        self.assertEqual([row["label"] for row in plan.holdings], ["First", "Refreshed"])
        self.assertEqual(plan.position_observations[0][1], last)

    def test_missing_and_blank_ids_are_skipped_and_numeric_ids_still_match(self):
        portfolio = {"holdings": [None, dict(self.holding(), id=0)]}
        imported = {"holdings": [None, {}, {"id": None}, {"id": ""}, {"id": " "}, {"id": 0, "label": "Refreshed"}]}
        plan = self.plan(portfolio, imported)
        self.assertEqual((plan.counts.skipped, plan.counts.updated), (5, 1))
        self.assertEqual([(row["id"], row["operation"]) for row in plan.rows], [("0", "update")])
        self.assertIsNone(plan.holdings[0])
        self.assertEqual(plan.holdings[1]["id"], 0)
        self.assertEqual(plan.holdings[1]["label"], "Refreshed")

    def test_padding_cannot_bypass_review_or_detach_a_new_review(self):
        from klenodi.reviewed_imports import prepare_reviewed_import, retain_reviewed_import

        stored = self.holding()
        portfolio = {"holdings": [stored]}
        provider = {"provider": "synthetic"}
        review = {"version": 1, "decisions": [{
            "id": "review",
            "collection": "holdings",
            "entity_id": "h",
            "changes": {"market_value": {"amount": 121}},
            "evidence": {"kind": "user_declaration", "source_ref": "synthetic-note"},
        }]}
        raw = {**provider, "holdings": [stored]}
        effective, _, state = prepare_reviewed_import(portfolio, raw, review)
        reviewed_portfolio, _ = merge_holdings(copy.deepcopy(portfolio), effective)
        retain_reviewed_import(reviewed_portfolio, raw, state)

        padded = {**provider, "holdings": [dict(stored, id=" h ")]}
        new_review = copy.deepcopy(review)
        new_review["decisions"][0]["entity_id"] = " h "
        for base, document in ((reviewed_portfolio, None), (portfolio, new_review)):
            with self.subTest(new_review=document is not None):
                before = copy.deepcopy((base, padded))
                with self.assertRaisesRegex(ValueError, "Changed ID bypasses a reviewed identity"):
                    prepare_reviewed_import(base, padded, document)
                self.assertEqual((base, padded), before)

    def test_reviewed_identity_cannot_collapse_after_same_batch_account_change(self):
        from klenodi.reviewed_imports import prepare_reviewed_import

        stored = self.holding()
        stored.update(account_id="account-a")
        stored["metadata"]["canonical_key"] = "synthetic:fund:alpha"
        moved = dict(stored, account_id="account-b")
        alias = dict(moved, id="alias")
        portfolio = {"holdings": [stored]}
        imported = {"provider": "synthetic", "holdings": [moved, alias]}
        before = copy.deepcopy((portfolio, imported))
        for reviewed_id in ("h", "alias"):
            with self.subTest(reviewed_id=reviewed_id):
                review = {"version": 1, "decisions": [{
                    "id": "review",
                    "collection": "holdings",
                    "entity_id": reviewed_id,
                    "changes": {"market_value": {"amount": 121}},
                    "evidence": {"kind": "user_declaration", "source_ref": "synthetic-note"},
                }]}
                with self.assertRaisesRegex(ValueError, "Canonical collapse changes a reviewed identity"):
                    prepare_reviewed_import(portfolio, imported, review, collapse_canonical=True)
                self.assertEqual((portfolio, imported), before)

    def test_cli_same_batch_collapse_preview_matches_write_and_repeated_import(self):
        from klenodi.cli import main

        first = self.holding()
        first.update(account_id="synthetic-account")
        first["metadata"]["canonical_key"] = "synthetic:fund:alpha"
        alias = copy.deepcopy(first)
        alias.update(id="source-alias", as_of="2026-10-09T01:00:00Z")
        alias["market_value"]["amount"] = 90
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            portfolio_path = root / "portfolio.json"
            source_path = root / "statement.json"
            log_path = root / "import.jsonl"
            portfolio = {"holdings": [], "activities": []}
            portfolio_path.write_text(json.dumps(portfolio))
            source = {"provider": "synthetic", "generated_at": "2026-10-10T00:00:00Z", "holdings": [first, alias]}
            source_path.write_text(json.dumps(source))
            args = [
                "import-statement", "--portfolio", str(portfolio_path),
                "--plugin", "normalized-statement-json", "--input", str(source_path),
                "--import-log", str(log_path), "--collapse-canonical",
                "--ingested-at", "2026-10-10T00:00:00Z",
            ]
            before = portfolio_path.read_bytes()
            reports = []
            for mode in ("--dry-run", "--write", "--write"):
                output, errors = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                    code = main([*args, mode])
                self.assertEqual(code, 0, errors.getvalue())
                reports.append(json.loads(output.getvalue()))
                if mode == "--dry-run":
                    self.assertEqual(portfolio_path.read_bytes(), before)
                    self.assertFalse(log_path.exists())
                elif len(reports) == 2:
                    accepted = portfolio_path.read_bytes()
                else:
                    self.assertEqual(portfolio_path.read_bytes(), accepted)

            self.assertEqual(reports[0]["dry_run_diff"], reports[1]["dry_run_diff"])
            self.assertEqual(reports[0]["dry_run_diff"]["summary"]["holdings"], {"create": 1, "update": 1, "noop": 0})
            self.assertEqual(reports[1]["holdings"]["inserted"], 1)
            self.assertEqual(reports[1]["holdings"]["collapsed"], 1)
            self.assertEqual(reports[2]["dry_run_diff"]["summary"]["holdings"], {"create": 0, "update": 0, "noop": 2})
            actual = json.loads(portfolio_path.read_text())["holdings"]
            self.assertEqual(len(actual), 1)
            self.assertEqual(actual[0]["id"], "h")
            self.assertEqual(actual[0]["market_value"]["amount"], 120)
            revisions = json.loads(portfolio_path.read_text())["extensions"]["rikdom_reviewed_imports"]["revisions"]
            self.assertEqual([h["id"] for h in revisions[0]["source"]["holdings"]], ["h", "source-alias"])
            self.assertEqual(source_path.read_text(), json.dumps(source))

    def test_statement_observations_are_persisted_and_reimport_is_noop(self):
        from klenodi.plugins import merge_statement_observations

        observation = {"id": "s", "provider": "test", "period_start": "2026-01-01", "period_end": "2026-01-31", "source": {"path": "synthetic.pdf", "sha256": "a" * 64, "page_count": 1}, "sections": [{"name": "Cash", "page": 1, "text": "Synthetic table"}]}
        portfolio = {"holdings": []}
        merged, counts = merge_statement_observations(portfolio, {"statement_observations": [observation]})
        self.assertEqual(merged["statement_observations"], [observation])
        self.assertEqual(counts.inserted, 1)
        _, counts = merge_statement_observations(merged, {"statement_observations": [observation]})
        self.assertEqual(counts.skipped, 1)
        self.assertEqual(len(merged["statement_observations"]), 1)
        partial = copy.deepcopy(observation)
        partial.pop("sections")
        _, counts = merge_statement_observations(merged, {"statement_observations": [partial]})
        self.assertEqual(merged["statement_observations"][0]["sections"], observation["sections"])
        self.assertEqual(counts.skipped, 1)

    def test_preflight_blocks_duplicates_and_malformed_sources_without_crashing(self):
        from klenodi.import_preflight import build_preflight_report

        observation = {"id": "s", "provider": "test", "period_start": "2026-01-01", "period_end": "2026-01-31", "source": {"path": "synthetic.pdf", "sha256": "a" * 64, "page_count": 1}}
        self.assertFalse(build_preflight_report({"holdings": []}, {"statement_observations": [observation, observation]})["ok"])
        malformed = {**observation, "source": None}
        self.assertFalse(build_preflight_report({"holdings": [], "statement_observations": [observation]}, {"statement_observations": [malformed]})["ok"])

    def test_conflicting_source_observation_fails_without_mutation(self):
        from klenodi.plugins import merge_statement_observations

        original = {"id": "s", "provider": "test", "period_start": "2026-01-01", "period_end": "2026-01-31", "source": {"path": "synthetic.pdf", "sha256": "a" * 64, "page_count": 1}}
        portfolio = {"holdings": [], "statement_observations": [original]}
        changed = copy.deepcopy(original)
        changed["source"]["sha256"] = "b" * 64
        before = copy.deepcopy(portfolio)
        with self.assertRaisesRegex(ValueError, "Conflicting statement observation"):
            merge_statement_observations(portfolio, {"statement_observations": [changed]})
        self.assertEqual(portfolio, before)

    def test_cli_persists_observation_only_import_and_reports_noop_on_repeat(self):
        from klenodi.cli import main

        observation = {"id": "s", "provider": "test", "period_start": "2026-01-01", "period_end": "2026-01-31", "source": {"path": "synthetic.pdf", "sha256": "a" * 64, "page_count": 1}}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            portfolio = json.loads(Path("tests/fixtures/portfolio.json").read_text())
            portfolio["schema_version"] = "1.7.0"
            (root / "portfolio.json").write_text(json.dumps(portfolio))
            statement = {"provider": "test", "generated_at": "2026-02-01T00:00:00Z", "statement_observations": [observation]}
            (root / "statement.json").write_text(json.dumps(statement))
            args = ["import-statement", "--data-dir", str(root), "--out-root", str(root / "out"), "--plugin", "normalized-statement-json", "--input", str(root / "statement.json"), "--write"]
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(args), 0)
            self.assertEqual(json.loads((root / "portfolio.json").read_text()).get("statement_observations"), [observation])
            self.assertEqual(json.loads(output.getvalue())["dry_run_diff"]["summary"]["statement_observations"]["create"], 1)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(args), 0)
            self.assertEqual(json.loads(output.getvalue())["statement_observations"]["skipped"], 1)
