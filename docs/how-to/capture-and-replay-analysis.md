# Capture and replay a performance analysis

Capture saves private copies of the selected inputs and the result, so you can
reproduce the calculation after the working portfolio changes.

![Capture saves the selected inputs and result. Export packages the run in a ZIP. Verify, restore, and replay the archive, or use replay-export to restore and compare the result in one step.](../assets/saved-analysis-workflow.png)

```sh
klenodi capture-analysis \
  --portfolio data-sample/historical-valuation-replay/portfolio.json \
  --snapshots data-sample/snapshots.jsonl \
  --fx-history data-sample/fx_rates.jsonl \
  --historical-valuations data-sample/historical-valuation-replay/replay.json \
  --historical-fx data-sample/historical-valuation-replay/historical-fx.json \
  --flow-valuations data-sample/historical-valuation-replay/flow-valuations.json \
  --output out/saved-analysis
klenodi export-analysis --run out/saved-analysis --output out/analysis.zip
klenodi verify-export --bundle out/analysis.zip
klenodi restore-analysis --bundle out/analysis.zip --output out/restored-analysis
klenodi replay-analysis --run out/restored-analysis
```

To restore and reproduce the archive in one step, use a fresh destination:

```sh
klenodi replay-export --bundle out/analysis.zip --restore-dir out/reproduced-analysis
```

On an exact match, `replay-export` publishes the destination and returns
`status: reproduced`, `restore_dir`, and the performance JSON under `result`.
Use `restore-analysis` to inspect incomplete or redacted archives.

`capture-analysis` takes the [performance calculation options](../reference/cli.md#performance)
and uses the same default portfolio, snapshot, and FX paths. Supply existing
local inputs and any required benchmark files. API callers can omit unused
snapshot or FX inputs to capture empty journals.

Replay verifies each declared file, runs the installed calculation on the
verified bytes, and matches the entire canonical performance JSON against
`result.json` exactly. Methods, evidence, warnings, and unavailable fields are
part of the comparison. Report files and generation times are outside it.

Replay uses normalized records, including captured provenance and reviewed
decisions. FX uses the saved selection time and any explicit knowledge cutoff.
Keep original statements and their matching importer environment separately
if you need to rerun an import.

## Environment and failure diagnostics

Replay and complete restore require the recorded OS, Python implementation and
major/minor version, distribution and module versions, dependencies, and
core code/resource digest. Obtain that environment separately. A source edit
can break compatibility even when the package version stays the same.

| Diagnostic | What it tells you |
| --- | --- |
| Missing input | The input or nested cache named in the error is absent. |
| Input or result mismatch | Input size or hash changed, or the recalculation differs. |
| Incompatible environment | The error names the mismatching environment field. |
| Omitted input | The export is available for inspection with `restore-analysis`. |

Exports are unencrypted. Trust the installed code and protect the archive as
you would the original inputs. Checksums verify file integrity.

## Review exports before sharing

```sh
klenodi export-analysis --run out/saved-analysis --output out/private.zip --dry-run
klenodi export-analysis --run out/saved-analysis --output out/share.zip --redacted --dry-run
klenodi export-analysis --run out/saved-analysis --output out/share.zip --redacted
```

Review the preview's file inventory before sharing. Full exports contain
private inputs and results. Redacted exports retain only environment and method
metadata, which can still identify a software setup.

For a provider restriction, omit its input role and retain the expected hash
and reason.

```sh
klenodi export-analysis --run out/saved-analysis --output out/restricted.zip \
  --omit-input historical_fx.market_series_file --omission-reason license --dry-run
```

Repeat `--omit-input` for additional roles. The archive still contains the
other selected private data. Selective omission and redaction both set
`replayable: false`.
