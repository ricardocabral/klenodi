# How to record a stock split or reverse split in Klenodi

Use `market-events preview` to compare the shares on two statements with a
split notice. The stock split formula is **shares before × new shares per
old share = shares after**. Klenodi records the difference in the activity
ledger. The holding stays as reported by the broker.

## Check the ratio against your statements

| Independent example | Before | Ratio | After | Ledger change |
| --- | ---: | ---: | ---: | ---: |
| 2-for-1 split | 10 | 2 | 20 | +10 |
| 1-for-5 reverse split | 100 | 0.2 | 20 | −80 |

Both examples end with the same balance. A closing statement alone cannot
tell you which event occurred. Check the account, instrument, effective date
and **unadjusted** quantities on either side. If a fractional share was
settled in cash, keep the settlement evidence for separate review. Klenodi
cannot infer cash or round shares to make a review pass.

For Brazilian shares, compare the monthly B3 position sheets with the
Movimentação activity export for the same broker, account and security.
Use the [B3 spreadsheet guide](importar-extrato-b3.md) to identify the files.
Separate intervening purchases and sales. The B3 statements are evidence
for a manual review. You still supply the notice and review JSON below.

For example, 103 shares in a 1-for-5 reverse split imply 20.6 shares. If the
statement lists 20, leave the 0.6 difference unresolved until you can check
the broker's fractional settlement. If a separate notice shows a payment of
USD 12 for that fraction, compare it with the cash entry independently.
Do not enter 20 as the exact result of 103 × 0.2.

## Preview two alternatives offline

After [installing Klenodi](../tutorials/first-portfolio.md), run these commands
at the repository root. The [split review](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/market-events/split-review.json)
and [reverse split review](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/market-events/reverse-review.json)
describe alternative histories of a synthetic holding. Apply only one to the copy.

```sh
sample=data-sample/market-events
scratch=$(mktemp -d)
cp "$sample/portfolio.json" "$scratch/portfolio.json"

uv run --offline --no-sync klenodi market-events preview --input "$sample/us.json" \
  --event synthetic-us-split --as-of 2026-02-01T00:00:00Z \
  --portfolio "$scratch/portfolio.json" --review "$sample/split-review.json"

uv run --offline --no-sync klenodi market-events preview --input "$sample/reverse.json" \
  --event synthetic-reverse --as-of 2026-02-01T00:00:00Z \
  --portfolio "$scratch/portfolio.json" --review "$sample/reverse-review.json"
```

Check for `status: ready`. Under `activities[0].corporate_action`, look for
`kind` of `split` or `reverse_split` and the matching `legs[0].quantity_delta`
from the table. A preview leaves the file unchanged.

## Record the 2-for-1 split once

```sh
uv run --offline --no-sync klenodi market-events apply --input "$sample/us.json" \
  --event synthetic-us-split --as-of 2026-02-01T00:00:00Z \
  --portfolio "$scratch/portfolio.json" --review "$sample/split-review.json" --write
```

Repeat this command with the same review. Expect `noop` and
`already_applied`. If another source already records a split at the same
instant, inspect both records before proceeding. Compare any later import
with the reviewed quantity. The command leaves prices and tax lots untouched.

If the issuer corrects the ratio to 3-for-1, the original ten shares become
30. Follow the [revision example](reconcile-profit-fx-and-split-revisions.md#replace-a-reviewed-split-revision)
to replace the effective event while retaining both notices. See the
[market event contract](../reference/market-events.md) for identity requirements.

[Português · Desdobramento e grupamento de ações](desdobramento-e-grupamento-de-acoes.md)
