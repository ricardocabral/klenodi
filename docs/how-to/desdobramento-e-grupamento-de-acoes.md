# Como conferir desdobramento e grupamento de ações na carteira

Compare as quantidades nos extratos da B3 antes e depois do evento com a
proporção divulgada pela empresa. O Klenodi permite conferir a conta e registrar
a variação no histórico sem alterar o saldo informado pela corretora.

## Confira o extrato da B3

1. Separe os [extratos de posição e movimentação](importar-extrato-b3.md) da
   mesma conta. Identifique o ativo, a data em que a mudança passou a valer e
   as operações próximas dessa data.
2. Multiplique a quantidade anterior, sem ajuste, pelo número de ações novas
   por ação antiga. Confira o resultado com a posição posterior. Se houver
   negociação no intervalo, separe seu efeito antes de atribuir a diferença
   ao evento.
3. Confira se a movimentação já registra o ajuste. O procedimento abaixo
   exige um aviso e uma revisão em JSON preparados separadamente. A planilha
   da B3 serve para conferência.

| Exemplo | Antes | Fator | Depois | Variação |
| --- | ---: | ---: | ---: | ---: |
| Desdobramento de uma ação em duas | 10 | 2 | 20 | +10 |
| Grupamento de cinco ações em uma | 100 | 0,2 | 20 | −80 |

Em um grupamento de cinco para uma, 103 ações resultariam em 20,6.
Se o extrato mostrar 20, deixe a diferença de 0,6 em revisão. Se o
comprovante de liquidação informar R$ 12 pela fração, confira esse crédito
separadamente na movimentação. O aviso de grupamento sozinho não comprova
o pagamento. Informar 20 como resultado exato de 103 × 0,2 falha na revisão.

## Simule os dois casos

Depois de [instalar o Klenodi](../tutorials/first-portfolio.md), execute na raiz
do projeto. A [carteira fictícia](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/market-events/portfolio.json)
tem 20 ações. Os [avisos de exemplo](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/market-events/us.json) e
o [aviso de grupamento](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/market-events/reverse.json) representam
duas histórias alternativas para esse saldo. Use apenas uma delas na cópia.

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

As prévias devem retornar `ready`. Confira em
`activities[0].corporate_action.legs[0].quantity_delta` os valores 10 e −80,
respectivamente. Se houver frações ou dinheiro pago em razão delas, guarde
os comprovantes para revisar separadamente. O Klenodi não arredonda a
quantidade nem calcula o pagamento.

## Evite registrar o evento duas vezes

Grave apenas o desdobramento na cópia temporária.

```sh
uv run --offline --no-sync klenodi market-events apply --input "$sample/us.json" \
  --event synthetic-us-split --as-of 2026-02-01T00:00:00Z \
  --portfolio "$scratch/portfolio.json" --review "$sample/split-review.json" --write
```

Repita o mesmo comando. O resultado `noop` com motivo `already_applied`
indica que a mesma revisão já foi registrada. Se outra fonte trouxer um
ajuste no mesmo instante, confira os registros e a identidade da conta antes de
prosseguir. Preços e lotes permanecem inalterados.

Se a empresa corrigir o fator de 2 para 3, a quantidade correta do exemplo
passa de 10 para 30. Siga a [revisão do evento](reconcile-profit-fx-and-split-revisions.md#replace-a-reviewed-split-revision)
para preservar o aviso original e substituir seu efeito.

[English · Stock splits and reverse splits](track-stock-splits.md)
