from __future__ import annotations

import json
import shutil
import subprocess
from html.parser import HTMLParser
import unittest
from pathlib import Path

DASHBOARD_TEMPLATE_PATH = Path(
    "plugins/quarto-portfolio-report/templates/dashboard.qmd"
)


def run_template(source: str, payload: dict, theme: dict[str, str] | None = None) -> dict:
    """Execute the real application script and capture the HTML it emits."""
    node = shutil.which("node")
    if node is None:
        raise unittest.SkipTest("Node.js is required for report JavaScript checks")
    runner = r"""
const fs = require('node:fs');
const vm = require('node:vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const scripts = [...input.source.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]);
const script = scripts.find(s => s.includes('window.KLENODI_REPORT.mount'));
if (!script) throw new Error('Application script missing');
const nodes = {};
const document = {documentElement: {}, getElementById(id) {
    return nodes[id] ||= {innerHTML: '', textContent: ''};
}};
vm.runInNewContext(script, {window: {KLENODI_REPORT: {mount: render => render(input.payload, 'en-US'), sourceDate: value => String(value || 'n/a'), sourceDateTime: value => String(value || 'n/a')}}, document,
    getComputedStyle: () => ({getPropertyValue: name => input.theme[name] ?? ''}), Intl, Date});
process.stdout.write(JSON.stringify(nodes));
"""
    completed = subprocess.run(
        [node, "-e", runner], input=json.dumps({"source": source, "payload": payload, "theme": theme or {}}),
        text=True, capture_output=True, timeout=10, check=True,
    )
    return json.loads(completed.stdout)


class DashboardJsSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = DASHBOARD_TEMPLATE_PATH.read_text(encoding="utf-8")

    def test_large_amounts_use_compact_labels_and_invalid_currency_falls_back(self) -> None:
        nodes = run_template(self.source, {
            "profile": {"base_currency": "US"},
            "sections": {"current_valuation": {
                "total_value_base": 999_999, "by_asset_class": {"stocks": 999_999},
            }},
        })
        self.assertEqual(nodes["base-ccy"]["textContent"], "USD")
        self.assertIn("1M USD", nodes["asset-legend"]["innerHTML"])

    def test_all_allocation_slices_use_the_theme_palette(self) -> None:
        colors = [f"#{index}a23b4" for index in range(1, 9)]
        nodes = run_template(self.source, {
            "sections": {"current_valuation": {
                "by_asset_class": {f"asset-{index}": index for index in range(1, 9)},
            }},
        }, theme={f"--chart-{index}": color for index, color in enumerate(colors, 1)})
        chart = nodes["asset-donut"]["innerHTML"]
        for color in colors:
            self.assertIn(f'stroke="{color}"', chart)

    def test_quality_fields_render_untrusted_text_without_html_injection(self) -> None:
        attack = '<img src=x onerror="alert(1)"> & unsafe'
        nodes = run_template(self.source, {
            "profile": {"display_name": attack, "base_currency": "EUR"},
            "sections": {"current_valuation": {"total_value_base": 26, "by_asset_class": {}},
                         "data_quality": {
                             "coverage": {"status": attack, "by_status": {attack: 1}},
                             "warnings": [attack], "excluded_holding_ids": [attack],
                             "artifacts": [{"label": attack, "href": 'reconciliation.json" onerror="alert(1)'}],
                         }},
        })
        html = nodes["data-quality"]["innerHTML"]
        self.assertIn("&lt;img", html)
        self.assertNotIn("<img", html)
        self.assertIn("26.00", nodes["total"]["textContent"])
        self.assertIn(attack, nodes["subtitle"]["textContent"])

        class Attributes(HTMLParser):
            def handle_starttag(self, tag, attrs):
                if tag == "a":
                    self.attrs = dict(attrs)
        parsed = Attributes()
        parsed.feed(html)
        self.assertNotIn("onerror", parsed.attrs)
        self.assertEqual(parsed.attrs["href"], 'reconciliation.json" onerror="alert(1)')


REPORT_TEMPLATE_PATH = Path("plugins/quarto-portfolio-report/templates/report.qmd")


class ReportTemplateContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.source = REPORT_TEMPLATE_PATH.read_text(encoding="utf-8")

    def test_allocation_and_history_charts_use_the_theme_palette(self) -> None:
        colors = [f"#{index}a23b4" for index in range(1, 9)]
        theme = {f"--rk-chart-{index}": color for index, color in enumerate(colors, 1)}
        theme.update({"--rk-chart-axis": "#123abc", "--rk-chart-line": "#987def"})
        nodes = run_template(self.source, {
            "profile": {"base_currency": "EUR"},
            "sections": {
                "asset_type_breakdown": {f"asset-{index}": index for index in range(1, 9)},
                "timeline": [
                    {"timestamp": "2026-01-01T00:00:00Z", "portfolio_value_base": 100},
                    {"timestamp": "2026-02-01T00:00:00Z", "portfolio_value_base": 200},
                ],
            },
        }, theme=theme)
        html = nodes["rk-app"]["innerHTML"]
        gradient = html.split("conic-gradient(", 1)[1].split(")", 1)[0]
        for color in colors:
            self.assertIn(color, gradient)
        self.assertIn('stroke="#123abc"', html)
        self.assertIn('stroke="#987def"', html)

    def test_top_holdings_table_rows_match_headers_and_show_core_base_value(self) -> None:
        nodes = run_template(self.source, {
            "profile": {"base_currency": "EUR"},
            "sections": {"current_valuation": {"total_value_base": 26},
                         "risk": {"top_holdings": [
                             {"id": "included", "amount": 1000, "currency": "JPY", "base_amount": 6},
                             {"id": "excluded", "amount": 50, "currency": "GBP", "base_amount": None, "excluded_reason": "fx_missing"},
                         ]}},
        })
        class Table(HTMLParser):
            def __init__(self):
                super().__init__()
                self.rows = []
                self.row = None
                self.in_cell = False
            def handle_starttag(self, tag, attrs):
                if tag == "tr":
                    self.row = []
                if tag in ("td", "th") and self.row is not None:
                    self.row.append("")
                    self.in_cell = True
            def handle_endtag(self, tag):
                if tag in ("td", "th"):
                    self.in_cell = False
                if tag == "tr" and self.row is not None:
                    self.rows.append(self.row)
                    self.row = None
            def handle_data(self, data):
                if self.in_cell:
                    self.row[-1] += data
        table = Table()
        table.feed(nodes["rk-app"]["innerHTML"])
        header, included, excluded = table.rows
        self.assertIn("Current base amount", header)
        self.assertEqual(len(header), len(included))
        self.assertEqual(len(header), len(excluded))
        base_index = header.index("Current base amount")
        self.assertIn("6.00", included[base_index])
        self.assertIn("Excluded: fx_missing", excluded[base_index])


if __name__ == "__main__":
    unittest.main()
