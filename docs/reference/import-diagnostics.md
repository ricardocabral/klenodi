# Import diagnostics and source identity

Source plugins emit `metadata.rikdom_import_diagnostics` with `version: 1`,
`history_coverage`, and `unsupported_events`. All first-party source hooks declare
these fields. Older third-party plugins receive explicit unknown coverage.

## Coverage

Each coverage entry has an opaque `scope`, `status` (`complete`, `partial`, or
`unknown`), and `event_types`. A complete period requires ISO `from`/`through`
dates. Source-calendar dates are inclusive; timezone interpretation belongs to
the source plugin. Core validates declared facts rather than guessing a locale.
See the [quantity evidence example](../how-to/enter-and-correct-activities.md#declare-the-evidence-for-a-quantity-comparison).

Quantity comparison additionally requires a single declaration bound to the
holding's verified `account_id` and `holding_id`, `status: "complete"`,
`history_origin: "inception"`, `opening_quantity: 0`, an IANA `timezone`, an
`evidence` reference, and compatible event categories including `buy` and `sell`.
The holding's timestamped `as_of` must lie within the declared source-calendar
coverage. Unsupported quantity events in the scope block comparison.

`position_basis: "trade"` selects `trade_at`; `position_basis: "settled"` selects
`settled_at`. Only a matching explicit `effective_at_basis` permits an absent
matching timestamp to use `effective_at`. Settled comparisons never use
`trade_at`. A present malformed or timezone-naive settlement timestamp is
ambiguous and yields `not_computable`, even with a usable effective timestamp.
Valid movements after the position timestamp are excluded; those exactly at it
are included. Unknown position basis and nonzero opening history remain
`not_computable`.

Raw B3 `Movimentação` preserves unknown timing basis, unverified account binding,
and partial history. Enrichment belongs in an explicitly reviewed normalized
statement; see the [B3 workflow](../how-to/enter-and-correct-activities.md#review-b3-movimentação-evidence).

Observed transaction limits do not prove the source's coverage. Import coverage
does not automatically mark a holding's instrument-return history complete.
Independent statements remain separate evidence; overlapping periods are not
automatically joined into complete lifetime coverage.

Each unsupported event has `source_ref`, `source_event`, and `reason`, with optional
`scope`, `affects_quantity`, and `affects_cash`. Empty means none observed in the
provided input; it is not a claim that the importer supports every possible event.

Successful writes preserve evidence under
`portfolio.extensions.rikdom_import_diagnostics.statements`, keyed by provider and
document fingerprint. Full run diagnostics are also in `import_log.jsonl`.
Generated reports can therefore show coverage without the original statement or log.

## Position continuity

The import preview and write response include
`dry_run_diff.position_continuity`. Python callers receive the same fields
from `klenodi.plugins.build_import_diff`. The version 1 object contains
`scopes`, `unscoped_holding_ids`, and `findings`. This is an advisory comparison
against the portfolio immediately before the import.

A scope pairs the explicit holding `account_id` with the holding provenance
source. For incoming rows without a provenance source, the statement provider
supplies the source. The latest comparable incoming `as_of` timestamp in that
scope appears as `statement_as_of`. An absent or offset-naive observation
timestamp is unknown for this comparison. Missing account or source evidence
puts the incoming ID in `unscoped_holding_ids`. Scopes describe rows seen in the
statement and report `coverage: "unknown"`. Entirely absent accounts and
activity-only statements supply no position scope for omission checks.

| Finding code | Evidence |
| --- | --- |
| `position_not_listed` | The stored position lacks a matching incoming holding or an unresolved alias, and its source and account appear in the statement. If both observation times are known, the incoming scope must be newer. The holding and its valuation remain recorded. |
| `position_identity_overlap` | An incoming row with no prior portfolio match shares an explicit instrument key with one other position in the same verified account. |
| `position_identity_ambiguous` | An incoming row with no prior portfolio match shares an explicit instrument key with multiple candidates or at least one unverified account. Known different accounts are independent. |
| `position_same_date_conflict` | Rows matched for merge assert different quantities or market values at the same offset-aware instant. The import applies the asserted refresh. |
| `position_older_observation` | The matched incoming observation predates the existing observation. The import retains the newer position. |
| `position_date_unknown` | A dated stored position has a matched incoming row with no comparable date. The import keeps its normal merge behavior. |
| `position_instrument_changed` | The same holding ID carries different explicit instrument keys. Inspect both `previous_canonical_key` and `canonical_key` before writing. |
| `position_account_changed` | A stable holding ID is bound to a different explicit account in the incoming row. Review the account binding. |

A finding identifies the affected holding, source, account, and relevant
observation timestamps when available. Overlap candidates may include other rows in this statement, even when the
import groups them under a single ID. Overlap and ambiguity findings include
`candidate_holding_ids` and the asserted `canonical_key`. Instrument keys
come from normalized evidence. Closure, zero quantity and complete account
coverage require independent evidence. The comparison itself changes no
holdings or merge decisions.

## Durable reviewed enrichment

`import-statement --review-file` stores mappings and coverage evidence separately
from source observations, retains previous normalized inputs, and blocks source
contradictions pending explicit revision-bound resolution. See
[reviewed recurring imports](reviewed-imports.md).

## Anonymous event identities

Plugins may emit `activity.metadata.rikdom_source_identity`:

```json
{
  "version": 1,
  "scope": "opaque-provider-account",
  "document_fingerprint": "opaque-normalized-document-fingerprint",
  "signature": "opaque-normalized-economic-row-signature",
  "occurrence": 0,
  "kind": "anonymous"
}
```

`kind` is `source`, `anonymous`, or `reviewed`. `source` means the identity is backed
by a source event/execution identifier. For anonymous rows, the plugin constructs
the fingerprint from a sorted multiset of normalized rows, retaining identical-row
multiplicity while ignoring row order and run timestamps. Core does not interpret
source columns, ticker conventions, or account naming rules.

When a parser adds source-identity evidence to a legacy stored event, reimport
cannot change already asserted economic fields under the same ID or idempotency
key, using the same whitespace normalization as the merge. Changing or dropping
asserted amounts, event types or charges blocks before writing; use an
auditable correction after reviewing the original statement. New metadata and
previously absent evidence can still be added. Events already backed by source
identifiers retain the existing source-update behavior.

The same document occurrence must retain its ID/key. Another document with
overlapping anonymous signatures in the same scope blocks before writing.
This preserves legitimate identical executions without guessing whether an
overlapping row describes an old execution or an additional one.

When two exports can differ in account detail, the plugin may add an opaque
`unscoped_signature` to an anonymous row with a known account. Its value is
the signature the plugin would emit without that account. Matching this value
against a different scope’s primary anonymous signature blocks an ambiguous
import in either order. Two known accounts remain distinct even when their
fallback signatures match. Re-export with consistent account detail before
retrying. Core never interprets the account or generates a fallback signature.

## Reviewed recovery

Prepare a normalized statement containing full copies of the already stored
events with their existing IDs/keys and the confirmed additional events with new
IDs/keys. Retain original source identity/provenance on the existing events;
additional reviewed events carry the affected document fingerprint and `kind:
"reviewed"`. Add this diagnostic field:

```json
{
  "identity_resolution": {
    "scope": "opaque-provider-account",
    "document_fingerprint": "overlapping-document",
    "existing_activity_ids": ["already-imported-event"],
    "new_activity_ids": ["confirmed-additional-event"],
    "reason": "Matched statement rows and confirmed an additional execution"
  }
}
```

Place it inside `metadata.rikdom_import_diagnostics`, alongside its required
version/coverage/unsupported fields. Preview through `normalized-statement-json`.
Existing identities must exist in the declared scope; new identities cannot
overwrite unrelated events. Only the explicitly mapped ambiguity is resolved.
Assigning fresh IDs to every row would duplicate existing transactions.

## Blocking preflight codes

| Code | Meaning |
| --- | --- |
| `INVALID_IMPORT_DIAGNOSTICS` | Malformed or unsupported evidence contract. |
| `AMBIGUOUS_IMPORT_IDENTITY` | Conflicting occurrence identity or unresolved anonymous overlap. |
| `CORRECTION_CONFLICT` | Invalid correction chain, colliding key/ID, immutable-event rewrite, or unsupported dependency. |

Blocked imports and previews do not append run logs or write canonical files.
