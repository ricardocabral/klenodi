from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent

from klenodi.plugin_engine.catalog import sync_asset_type_catalog
from klenodi.plugin_engine.contract_runner import discover_fixtures, run_case
from klenodi.plugin_engine.errors import PluginTypeError
from klenodi.plugin_engine.loader import discover_plugins
from klenodi.plugin_engine.pipeline import (
    build_asset_type_catalog,
    build_asset_type_catalog_with_warnings,
)


BRAZIL_CNPJ_REGEX = r"^\d{14}$"
BRAZIL_INDEXER_ENUM = ["CDI_DI_OVER", "IPCA", "SELIC", "PREFIXADO"]


class AssetTypeCatalogPluginTests(unittest.TestCase):
    def test_brazil_catalog_plugin_is_discoverable(self) -> None:
        manifests = discover_plugins("plugins")
        by_name = {item.name: item for item in manifests}

        self.assertIn("asset-types-br-catalog", by_name)
        self.assertIn("asset-type/catalog", by_name["asset-types-br-catalog"].plugin_types)

    def test_wave_1_roadmap_ids_are_available(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        ids = {item["id"] for item in catalog}
        expected = {"fii", "tesouro_direto", "lci", "lca", "cri", "cra"}
        self.assertTrue(expected.issubset(ids), msg=f"Missing ids: {sorted(expected - ids)}")

    def test_wave_2_roadmap_ids_are_available(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        ids = {item["id"] for item in catalog}
        expected = {"debenture_incentivada", "debenture_infra", "bdr", "coe"}
        self.assertTrue(expected.issubset(ids), msg=f"Missing ids: {sorted(expected - ids)}")

    def test_wave_3_roadmap_ids_are_available(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        ids = {item["id"] for item in catalog}
        expected = {"fidc_cota", "fiagro_cota"}
        self.assertTrue(expected.issubset(ids), msg=f"Missing ids: {sorted(expected - ids)}")

    def test_wave_4_roadmap_ids_are_available(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        ids = {item["id"] for item in catalog}
        expected = {"acao", "etf", "cdb", "lig", "lf", "debenture", "fundo_investimento", "previdencia_privada"}
        self.assertTrue(expected.issubset(ids), msg=f"Missing ids: {sorted(expected - ids)}")

    def test_convention_fields_include_cnpj_pattern_and_indexer_enum(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        by_id = {item["id"]: item for item in catalog}

        debt_with_issuer = ("lci", "lca", "debenture_incentivada", "debenture_infra")
        for asset_id in debt_with_issuer:
            attrs = {a["id"]: a for a in by_id[asset_id]["instrument_attributes"]}
            self.assertEqual(attrs["issuer_cnpj"].get("pattern"), BRAZIL_CNPJ_REGEX)
            self.assertEqual(attrs["indexer"].get("enum"), BRAZIL_INDEXER_ENUM)
            self.assertIn("tax_profile.ir_pf_treatment", attrs)
            self.assertIn("tax_profile.source_rule_ref", attrs)

        for asset_id in ("cri", "cra"):
            attrs = {a["id"]: a for a in by_id[asset_id]["instrument_attributes"]}
            self.assertEqual(attrs["securitizadora_cnpj"].get("pattern"), BRAZIL_CNPJ_REGEX)
            self.assertEqual(attrs["indexer"].get("enum"), BRAZIL_INDEXER_ENUM)
            self.assertIn("tax_profile.ir_pf_treatment", attrs)
            self.assertIn("tax_profile.source_rule_ref", attrs)

    def test_type_specific_attributes_are_encoded(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        by_id = {item["id"]: item for item in catalog}

        bdr_attrs = {a["id"] for a in by_id["bdr"]["instrument_attributes"]}
        self.assertTrue(
            {"bdr_level", "depositary_cnpj", "underlying_identifier", "parity_ratio"}.issubset(bdr_attrs)
        )

        coe_attrs = {a["id"] for a in by_id["coe"]["instrument_attributes"]}
        self.assertTrue({"modalidade", "underlying_reference", "payoff_formula"}.issubset(coe_attrs))

        fidc_attrs = {a["id"] for a in by_id["fidc_cota"]["instrument_attributes"]}
        self.assertTrue({"class_id", "subclass_type", "open_closed"}.issubset(fidc_attrs))

        fiagro_attrs = {a["id"] for a in by_id["fiagro_cota"]["instrument_attributes"]}
        self.assertTrue({"class_id", "target_chain", "fiagro_strategy"}.issubset(fiagro_attrs))

    def test_new_assets_required_fields_are_encoded(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        by_id = {item["id"]: item for item in catalog}

        acao_attrs = {a["id"]: a for a in by_id["acao"]["instrument_attributes"]}
        self.assertTrue(acao_attrs["share_class"]["required"])
        self.assertEqual(acao_attrs["share_class"].get("enum"), ["ON", "PN", "PNA", "PNB", "UNIT"])

        etf_attrs = {a["id"]: a for a in by_id["etf"]["instrument_attributes"]}
        self.assertTrue(etf_attrs["underlying_class"]["required"])
        self.assertEqual(
            etf_attrs["underlying_class"].get("enum"),
            ["RENDA_VARIAVEL", "RENDA_FIXA", "CRIPTO", "COMMODITIES", "INTERNACIONAL"],
        )

        fund_attrs = {a["id"]: a for a in by_id["fundo_investimento"]["instrument_attributes"]}
        self.assertTrue(fund_attrs["category"]["required"])
        self.assertEqual(
            fund_attrs["category"].get("enum"),
            ["RENDA_FIXA", "MULTIMERCADO", "ACOES", "CAMBIAL", "FIC", "FIDC", "PREVIDENCIARIO"],
        )

        prev_attrs = {a["id"]: a for a in by_id["previdencia_privada"]["instrument_attributes"]}
        self.assertTrue(prev_attrs["plan_type"]["required"])
        self.assertEqual(prev_attrs["plan_type"].get("enum"), ["PGBL", "VGBL"])
        self.assertTrue(prev_attrs["provider_cnpj"]["required"])
        self.assertEqual(prev_attrs["provider_cnpj"].get("pattern"), BRAZIL_CNPJ_REGEX)
        self.assertTrue(prev_attrs["tax_regime"]["required"])
        self.assertEqual(prev_attrs["tax_regime"].get("enum"), ["PROGRESSIVO", "REGRESSIVO"])

    def test_debenture_regime_constraints_are_encoded(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        by_id = {item["id"]: item for item in catalog}

        debenture_attrs = {a["id"]: a for a in by_id["debenture"]["instrument_attributes"]}
        self.assertIn("tax_benefit_regime", debenture_attrs)
        self.assertFalse(debenture_attrs["tax_benefit_regime"]["required"])
        self.assertEqual(debenture_attrs["tax_benefit_regime"].get("enum"), ["NAO_INCENTIVADA"])

        incentivada_attrs = {a["id"]: a for a in by_id["debenture_incentivada"]["instrument_attributes"]}
        self.assertIn("tax_benefit_regime", incentivada_attrs)
        self.assertTrue(incentivada_attrs["tax_benefit_regime"]["required"])
        self.assertEqual(incentivada_attrs["tax_benefit_regime"].get("enum"), ["LEI_12431"])

        infra_attrs = {a["id"]: a for a in by_id["debenture_infra"]["instrument_attributes"]}
        self.assertIn("tax_benefit_regime", infra_attrs)
        self.assertTrue(infra_attrs["tax_benefit_regime"]["required"])
        self.assertEqual(infra_attrs["tax_benefit_regime"].get("enum"), ["LEI_14801"])

    def test_bdr_underlying_fields_patterns_are_encoded(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        by_id = {item["id"]: item for item in catalog}

        attrs = {a["id"]: a for a in by_id["bdr"]["instrument_attributes"]}
        self.assertEqual(attrs["underlying_country"].get("pattern"), r"^[A-Z]{2}$")
        self.assertEqual(attrs["underlying_isin"].get("pattern"), r"^[A-Z]{2}[A-Z0-9]{9}\d$")

    def test_lifecycle_fields_are_present_for_credit_and_securitized_assets(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        by_id = {item["id"]: item for item in catalog}

        for asset_id in (
            "tesouro_direto",
            "lci",
            "lca",
            "cri",
            "cra",
            "debenture_incentivada",
            "debenture_infra",
            "coe",
        ):
            attrs = {a["id"] for a in by_id[asset_id]["instrument_attributes"]}
            self.assertIn("issue_date", attrs)
            self.assertIn("maturity_date", attrs)

    def test_credit_and_securitized_assets_do_not_share_attribute_instances(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        by_id = {item["id"]: item for item in catalog}

        pairs = [
            ("lci", "lca"),
            ("lci", "debenture"),
            ("debenture", "debenture_incentivada"),
            ("debenture_incentivada", "debenture_infra"),
            ("cri", "cra"),
        ]

        for left_id, right_id in pairs:
            left_attrs = by_id[left_id]["instrument_attributes"]
            right_attrs = by_id[right_id]["instrument_attributes"]
            self.assertIsNot(left_attrs, right_attrs)

            left_by_attr_id = {attr["id"]: attr for attr in left_attrs}
            right_by_attr_id = {attr["id"]: attr for attr in right_attrs}
            shared_attr_ids = set(left_by_attr_id) & set(right_by_attr_id)

            for attr_id in shared_attr_ids:
                left_attr = left_by_attr_id[attr_id]
                right_attr = right_by_attr_id[attr_id]
                self.assertIsNot(left_attr, right_attr, msg=f"{left_id}/{right_id} shared '{attr_id}' dict")
                if "enum" in left_attr and "enum" in right_attr:
                    self.assertIsNot(
                        left_attr["enum"],
                        right_attr["enum"],
                        msg=f"{left_id}/{right_id} shared '{attr_id}' enum list",
                    )


class AssetTypeCatalogDispatchTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def write_plugin(self, name, code, **manifest_overrides) -> Path:
        plugin_dir = self.root / name
        plugin_dir.mkdir()
        manifest = {
            "name": name,
            "version": "1.0.0",
            "api_version": "1.0",
            "plugin_types": ["asset-type/catalog"],
            "module": "plugin",
            "class_name": "Plugin",
            **manifest_overrides,
        }
        (plugin_dir / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
        (plugin_dir / "plugin.py").write_text(
            "from klenodi.plugin_engine.hookspecs import hookimpl\n" + dedent(code),
            encoding="utf-8",
        )
        return plugin_dir

    def test_contract_keeps_all_raw_entries_and_builder_merges_in_dispatch_order(self) -> None:
        plugin = self.write_plugin("a-catalog", """
            class Plugin:
                @hookimpl(specname="asset_type_catalog", tryfirst=True)
                def preferred(self, ctx):
                    return [{"id": "shared", "label": "preferred"}, "not an entry", {"id": None}]

                @hookimpl
                def asset_type_catalog(self, ctx):
                    return [{"id": " shared ", "label": "conventional"}, {"id": "conventional"}]

                @hookimpl(specname="asset_type_catalog", trylast=True)
                def fallback(self, ctx):
                    return [{"id": "fallback"}, {"id": " "}, {}]
            """)
        self.write_plugin("z-catalog", """
            class Plugin:
                @hookimpl(specname="asset_type_catalog")
                def entries(self, ctx):
                    return [{"id": "shared", "label": "later plugin"}, {"id": "later"}]
            """)
        fixture_dir = plugin / "fixtures" / "catalog"
        fixture_dir.mkdir(parents=True)
        (fixture_dir / "case.json").write_text('{"hook": "asset_type_catalog"}', encoding="utf-8")
        raw_entries = [
            {"id": "shared", "label": "preferred"}, "not an entry", {"id": None},
            {"id": " shared ", "label": "conventional"}, {"id": "conventional"},
            {"id": "fallback"}, {"id": " "}, {},
        ]
        (fixture_dir / "expected.json").write_text(json.dumps(raw_entries), encoding="utf-8")
        (case,) = discover_fixtures(self.root)
        result = run_case(case, self.root, self.root)
        if result.error:
            raise result.error
        self.assertEqual(result.payload, case.expected_payload)
        self.assertEqual(build_asset_type_catalog_with_warnings(self.root), ([
            {"id": "shared", "label": "preferred"},
            {"id": "conventional"},
            {"id": "fallback"},
            {"id": "later"},
        ], []))

    def test_catalog_fixture_cannot_certify_a_hook_excluded_from_discovery(self) -> None:
        plugin = self.write_plugin("only-source", """
            class Plugin:
                @hookimpl
                def asset_type_catalog(self, ctx):
                    return [{"id": "unexpected"}]
            """, plugin_types=["source/input"])
        fixture = plugin / "fixtures" / "catalog"
        fixture.mkdir(parents=True)
        (fixture / "case.json").write_text('{"hook": "asset_type_catalog"}', encoding="utf-8")
        (fixture / "expected.json").write_text('[{"id":"unexpected"}]', encoding="utf-8")

        (case,) = discover_fixtures(self.root)
        self.assertIsInstance(run_case(case, self.root, self.root).error, PluginTypeError)
        self.assertEqual(build_asset_type_catalog_with_warnings(self.root), ([], []))

    def test_bad_neighbors_leave_valid_plugins_and_lists_available(self) -> None:
        broken_manifest = self.root / "bad-manifest"
        broken_manifest.mkdir()
        (broken_manifest / "plugin.json").write_text("{", encoding="utf-8")
        self.write_plugin("bad-load", "", module="missing")
        self.write_plugin("bad-registration", """
            class Plugin:
                @hookimpl
                def asset_type_catalog(self, ctx, unknown):
                    return []
            """)
        self.write_plugin("empty", """
            class Plugin:
                @hookimpl
                def asset_type_catalog(self, ctx):
                    return []
            """)
        self.write_plugin("mixed", """
            class Plugin:
                @hookimpl
                def asset_type_catalog(self, ctx):
                    return {"id": "invalid-payload"}

                @hookimpl(specname="asset_type_catalog")
                def entries(self, ctx):
                    return [{"id": "kept"}]
            """)
        self.write_plugin("null-result", """
            class Plugin:
                @hookimpl
                def asset_type_catalog(self, ctx):
                    return None
            """)
        self.write_plugin("throwing", """
            class Plugin:
                @hookimpl
                def asset_type_catalog(self, ctx):
                    raise RuntimeError("boom")
            """)
        self.write_plugin("undeclared", """
            raise RuntimeError("undeclared plugin was loaded")
            """, plugin_types=["source/input"])
        self.write_plugin("untagged", """
            class Plugin:
                def asset_type_catalog(self, ctx):
                    return [{"id": "helper"}]
            """)
        self.write_plugin("valid", """
            class Plugin:
                @hookimpl(specname="asset_type_catalog")
                def entries(self, ctx):
                    return [{"id": "valid"}]
            """)

        catalog, warnings = build_asset_type_catalog_with_warnings(self.root)

        self.assertEqual(catalog, [{"id": "kept"}, {"id": "valid"}])
        self.assertEqual(len(warnings), 7)
        expected = [
            "Skipping plugin directory 'bad-manifest': failed to load manifest",
            "Skipping catalog plugin 'bad-load': failed to load",
            "Skipping catalog plugin 'bad-registration': failed to load",
            "Catalog plugin 'mixed': hook returned non-list payload",
            "Skipping catalog plugin 'null-result': hook returned non-list payload",
            "Skipping catalog plugin 'throwing': hook error (boom)",
            "Skipping catalog plugin 'untagged': missing asset_type_catalog hook",
        ]
        for warning, prefix in zip(warnings, expected, strict=True):
            self.assertTrue(warning.startswith(prefix), msg=warning)

    def test_discovery_failure_returns_warning_not_exception(self) -> None:
        invalid_root = self.root / "not-a-directory"
        invalid_root.touch()

        catalog, warnings = build_asset_type_catalog_with_warnings(invalid_root)

        self.assertEqual(catalog, [])
        self.assertEqual(len(warnings), 1)
        self.assertTrue(warnings[0].startswith("Asset type catalog discovery failed:"))

    def test_sync_keeps_original_entries_and_counts_unique_nonblank_string_ids(self) -> None:
        self.write_plugin("sync-catalog", """
            class Plugin:
                @hookimpl
                def asset_type_catalog(self, ctx):
                    return [
                        {"id": "stock", "label": "plugin stock"},
                        {"id": 8},
                        {"id": "new", "label": "first"},
                        {"id": " new ", "label": "second"},
                    ]
            """)
        original = [{"id": " stock ", "label": "local stock"}, {"id": "stock"}, {"id": " "}, {"id": 7}, None]
        existing = original.copy()
        portfolio = {"asset_type_catalog": existing, "holdings": [{"id": "original"}]}

        self.assertEqual(sync_asset_type_catalog(portfolio, self.root), ({"added": 1, "total": 2}, []))
        self.assertEqual(sync_asset_type_catalog(portfolio, self.root), ({"added": 0, "total": 2}, []))
        self.assertIs(portfolio["asset_type_catalog"], existing)
        self.assertEqual(portfolio, {
            "asset_type_catalog": [*original, {"id": "new", "label": "first"}],
            "holdings": [{"id": "original"}],
        })

    def test_sync_initializes_missing_or_non_list_catalog(self) -> None:
        for portfolio in ({}, {"asset_type_catalog": {}}, {"asset_type_catalog": None}):
            with self.subTest(portfolio=portfolio):
                self.assertEqual(sync_asset_type_catalog(portfolio, self.root), ({"added": 0, "total": 0}, []))
                self.assertEqual(portfolio, {"asset_type_catalog": []})


class BrEtfCatalogTests(unittest.TestCase):
    def test_etf_ticker_pattern_accepts_digit_prefix(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        by_id = {item["id"]: item for item in catalog}
        for entry_id in ("etf", "etf_b5p211"):
            attrs = {a["id"]: a for a in by_id[entry_id]["instrument_attributes"]}
            pattern = attrs["b3_ticker"].get("pattern")
            self.assertIsNotNone(
                pattern, f"expected b3_ticker pattern on {entry_id}"
            )
            self.assertRegex("B5P211", pattern)
            self.assertRegex("BOVA11", pattern)

    def test_etf_entries_declare_economic_exposure_summing_to_100(self) -> None:
        catalog = build_asset_type_catalog("plugins")
        etf_entries = [item for item in catalog if item["id"].startswith("etf_")]
        self.assertTrue(etf_entries, "expected specialised ETF entries in catalog")
        for entry in etf_entries:
            exposure = entry.get("economic_exposure")
            self.assertIsNotNone(
                exposure, msg=f"{entry['id']} should declare economic_exposure"
            )
            total = sum(line["weight_pct"] for line in exposure["breakdown"])
            self.assertGreaterEqual(total, 99.5, msg=f"{entry['id']} sum={total}")
            self.assertLessEqual(total, 100.5, msg=f"{entry['id']} sum={total}")


if __name__ == "__main__":
    unittest.main()
