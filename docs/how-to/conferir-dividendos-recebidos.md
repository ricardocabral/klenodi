# Como conferir dividendos recebidos em duas corretoras

Com o `klenodi income`, confira dividendos e juros registrados nos extratos,
por mês e por moeda. Use as referências de cada evento para comparar o relatório
com o documento da corretora. Quando a retenção estiver em uma linha separada,
o valor líquido pode ficar indisponível até você confirmar a vinculação.

## Gere o relatório com dados fictícios

Use a [carteira de exemplo](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/received-dividends/portfolio.json)
e o [plano de proventos](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/received-dividends/income-plan.json).
Execute o exemplo na raiz do repositório, após `make sync`.

```sh
scratch=$(mktemp -d)
sample=data-sample/received-dividends

uv run --offline --no-sync klenodi income \
  --portfolio "$sample/portfolio.json" \
  --income-plan "$sample/income-plan.json" \
  --start 2026-02-01 --end 2026-02-28 \
  --out-dir "$scratch/income"
```

O comando grava `income.md` e `income.json` no diretório temporário. Abra a
seção **Monthly** de `income.md`. O exemplo retorna dois eventos lançados, em
moedas distintas.

| Corretora fictícia | Moeda | Bruto | Retenção vinculada | Líquido |
| --- | --- | ---: | ---: | ---: |
| Alfa | USD | 47,60 | 0,00 | 47,60 |
| Beta | BRL | 86,40 | Indisponível | Indisponível |

Na Alfa, o próprio lançamento informa retenção zero. Na Beta, a carteira
registra R$ 12,96 de retenção como atividade separada. O relatório mantém o
bruto de R$ 86,40 e deixa o líquido indisponível, pois a linha do tributo ainda
precisa ser vinculada ao pagamento com base no extrato. No JSON, a linha de BRL
em `monthly` tem `net.total: null` e `net.unavailable_count: 1`.

## Confira cada lançamento no extrato

1. Use `events[].activity_id` e, quando disponível, `account_id` em `income.json`
   para localizar o lançamento correspondente no `portfolio.json`.
2. Confira a moeda, a data contábil, a base bruta ou líquida e a referência de
   origem `source_ref`, quando presente. Guarde o extrato para revisar ausências.
3. Mantenha os totais por moeda. Um subtotal conhecido com eventos indisponíveis
   indica cobertura parcial. Se a origem só informar um valor de base
   desconhecida, como pode ocorrer na B3, o bruto e o líquido ficam indisponíveis.

Para trabalhar com seus arquivos, comece pelo [guia de importação da B3](importar-extrato-b3.md)
ou pelo [fluxo geral de importação](import-a-statement.md). Se o extrato comprovar
uma correção, use o [fluxo de correção auditável](enter-and-correct-activities.md).

## Compare o anunciado com o recebido

No exemplo, o anúncio de R$ 32,15 aparece em **Announced income**. O estado
`unlinked` em **Payment reconciliation** indica que falta uma vinculação
revisada a um pagamento. Esse anúncio não soma ao bruto recebido de R$ 86,40
e seu estado não prova atraso da corretora.

## Confira um pagamento em parcelas

Imagine um anúncio de US$ 50 brutos com dois pagamentos vinculados. Com o
primeiro crédito de US$ 20 brutos, a diferença em **Payment reconciliation**
é −US$ 30. Se a outra corretora registrar US$ 25 líquidos e US$ 5 de retenção
no mesmo lançamento, a segunda parcela bruta é US$ 30 e a diferença passa a
zero. Confira as duas linhas em **Linked receipts** no `income.md`.

No JSON, consulte `planning.reconciliation[].payment_details` e
`received_minus_expected`. Quando faltar a retenção necessária para comparar
as bases, ou uma correção mudar a conta exigida pelo vínculo, confira
`reason_code`. O subtotal conhecido pode continuar disponível mesmo quando
a diferença fica indefinida. Uma diferença negativa, por si só, não comprova
atraso.

Use o [calendário de proventos](calendario-de-proventos.md) para consultar datas
publicadas e o relatório `income` para conferir os lançamentos. O
[guia do relatório de rendimentos](summarize-income.md) detalha os diagnósticos
e as regras de comparação com um plano de proventos.
