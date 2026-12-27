# Plugin Architecture

Klenodi uses [Pluggy](https://pluggy.readthedocs.io/) to extend how it reads
statements, fetches market data, and presents results while keeping validation
and calculations in core.

## What a plugin is

The loader reads `plugins/<plugin-name>/plugin.json` to find the module and
Python class. The class registers its `@hookimpl` methods in-process. See the
[manifest fields](../reference/plugin-manifest.md) and the
[plugin engine](../../src/klenodi/plugin_engine/) implementation.

## Core and extension flow

![Import plugins normalize statements for core validation and merge into local records. Connector queries return provider data, which can be explicitly normalized into local price and FX inputs. Core uses validated inputs in calculations, and output plugins render results.](../assets/plugin-data-flow.png)

Users explicitly request provider queries and normalization. Storage plugins can
mirror local records. External tools can read records and calculation results
with their provenance and limitations. See [product scope](product-scope.md) for
where investment decisions and application services belong.

## Plugin categories and supported hooks

`PhaseName` (`src/klenodi/plugin_engine/contracts.py`) defines the accepted category
vocabulary. The [hooks reference](../reference/plugin-hooks.md) defines actual
runtime capabilities and stability; categories alone do not create hooks.

| Category | Supported role | Boundary |
| --- | --- | --- |
| `source/input` | Normalize statements | Core validates and merges supplied facts. |
| `external/connector` | Explicit read-only provider queries | Plugin owns operations, transport, authentication, and provider dependencies. |
| `enrichment` | Normalized local price/FX series and historical lookups | API 1.2 contract; core validates dated inputs and lookup results. |
| `asset-type/catalog` | Supply typed asset definitions | Regional definitions stay in catalogs. |
| `output` | Render reports or exports | Layout, labels, and presentation dependencies stay in the plugin. |
| `state/storage` | Mirror/query canonical files | Query backends do not replace canonical JSON/JSONL. |
| `observability` / audit hooks | Emit runtime and audit events | Hooks describe events; they do not implement a monitoring service. |

Other accepted labels include `transform`, `strategy/decision`, `execution`,
`risk/compliance`, `orchestration`, `auth/security`, `notification`, and
`simulation/backtest`. They are classification vocabulary, not a promised core
lifecycle or backlog. Extension libraries can consume files and Python APIs
without adding hooks. Any new core hook needs a demonstrated records, validation,
or shared calculation requirement and a versioned behavioral contract.

## Dispatch semantics

- **`firstresult=True`** hooks select one plugin result. Use one active plugin
  per run for these phases: `source_input`, `output`, `state_storage_sync`,
  `state_storage_query`, `state_storage_health`, `connector_describe`,
  `connector_query`, `enrichment`.
- **Fan-out** hooks collect from all registered plugins:
  `asset_type_catalog` (merged by `id`), `observability`, `audit_trail`.
- `audit_trail` is a cross-cutting hook for auditable events.

One plugin owns each `firstresult` result. Fan-out lets plugins contribute to
shared catalogs and runtime or audit events.

## External connectors

`connector describe` validates the plugin's capability description.
`connector query` dispatches one advertised operation with detached JSON
parameters. Both hooks are Experimental and were added in plugin API `1.1`.
The [brapi plugin](../../plugins/brapi/README.md) uses REST. The contract can
also accommodate MCP clients.

Core wraps the provider's raw `data` with the operation, connector and plugin
versions, and UTC retrieval time. Provider warnings, errors, and unknown
values such as `null` remain intact. Use the provider's designated credential
channel. See the [connector hook reference](../reference/plugin-hooks.md#connector-hooks)
for the request and response envelopes.

### Ownership of acquisition and financial meaning

Provider plugins own transport, authentication, coverage, quotas, costs, and
licenses. The [enrichment contract](../reference/enrichment.md) validates
explicitly selected local [price and FX series](../reference/market-series.md)
for [historical valuation](../reference/historical-valuation.md). A plugin can
implement both contracts. Holdings and received cash flows require portfolio
evidence. See [reviewed market events](../reference/market-events.md) for how
announcements are handled.

Snapshots acquire FX when you select a connector with `--fx-provider`.
Core handles local history and FX locks. [Saved analyses](../how-to/capture-and-replay-analysis.md)
replay from their captured normalized inputs.

## Operational safety

Load plugins you trust. Plugin code runs with the user's privileges as soon as
Python imports it, including during `connector describe`. The plugin author
is responsible for honoring `readOnly`. Use a separate runner for enforced
isolation.

For explicit queries, the host passes the supplied operation and parameters.
Plugin authors should request the minimum data, use scoped credentials, redact
diagnostics, validate write paths and options, and surface missing dependencies
or degraded results. Use library calls where available. Credential management
belongs to the provider adapter or OS, and scheduling belongs to external tooling.

## Determinism contract

V1 data hooks require at least one [contract-test fixture](../reference/plugin-hooks.md#contract-test-fixtures).
The runner invokes each hook twice in fresh temporary directories and compares
canonical JSON byte for byte, so repeated imports produce reviewable diffs.
Connector fixtures check offline descriptions and raw query results before the
host adds acquisition time. Live provider data can change between queries.

## See also

- [Product scope and extension ownership](product-scope.md)
- [Plugin compatibility & stability](plugin-compatibility.md) — `api_version` policy.
- [Plugin manifest reference](../reference/plugin-manifest.md)
- [Plugin hooks reference](../reference/plugin-hooks.md)
- [Author your first plugin tutorial](../tutorials/first-plugin.md)

## Calculation and source boundaries

Source plugins map accounts and events and emit normalized facts independently
of portfolio state. They pass explicit decimal separators, date formats and
timezones to `parse_decimal` and `normalize_datetime`. Core validates JSON
numbers and timezone-aware timestamps, compares opaque identities and scopes,
and preserves ledger integrity and provenance. Output plugins choose labels,
language, layout, and grouping. Preferences live in portfolio and policy data.
