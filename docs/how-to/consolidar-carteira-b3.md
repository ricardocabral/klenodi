# Como consolidar a carteira de duas corretoras com o Excel da B3

Use o **Relatório Consolidado mensal** para registrar posições e o **Extrato de
Movimentação** para importar operações e proventos. Selecione as instituições
que quer acompanhar na Área do Investidor e revise cada arquivo separadamente.
Com os arquivos baixados, o Klenodi faz a importação localmente.

## Escolha o arquivo para cada tarefa

| O que você quer registrar | Arquivo em Excel | O que conferir antes de gravar |
| --- | --- | --- |
| Saldo dos investimentos | Relatório Consolidado mensal, com abas de posição | Mês de referência, instituição, conta quando informada, quantidade e valor observado. |
| Operações e proventos | Extrato com a aba `Movimentação` | Instituições e período escolhidos no portal, dúvidas na identificação de operações e linhas sem suporte. |

O saldo observado e as movimentações ficam em campos diferentes da carteira.
Para baixar os arquivos e conferir quais abas são aceitas, veja o [guia de
importação do extrato da B3](importar-extrato-b3.md).

## Teste com duas corretoras fictícias

O [Excel de posições](https://raw.githubusercontent.com/ricardocabral/klenodi/main/data-sample/b3-consolidation/positions.xlsx)
mostra `ZZZA3` em duas instituições. O [Excel de movimentações](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/b3-consolidado-mensal/fixtures/movimentacao_minimal/input.xlsx)
contém operações e proventos na primeira instituição e transferências de
custódia na segunda. Os dois arquivos foram criados do zero com valores
fictícios. Use a raiz do repositório após `make sync` para seguir o exemplo.

```sh
scratch=$(mktemp -d)
cp data-sample/portfolio.json "$scratch/portfolio.json"
posicoes=data-sample/b3-consolidation/positions.xlsx
movimentos=plugins/b3-consolidado-mensal/fixtures/movimentacao_minimal/input.xlsx

importar_b3() {
  uv run --offline --no-sync klenodi import-statement \
    --portfolio "$scratch/portfolio.json" \
    --import-log "$scratch/import_log.jsonl" \
    --out-root "$scratch/out" --plugins-dir plugins \
    --plugin b3-consolidado-mensal --input "$1" --reconcile "$2"
}

importar_b3 "$posicoes" --dry-run
importar_b3 "$movimentos" --dry-run
```

Em `dry_run_diff.summary`, o primeiro arquivo propõe **duas posições** e zero
atividades. A Alfa tem 10 unidades, com valor observado de R$ 142,60. A Beta tem
4 unidades, com valor observado de R$ 57,04. As posições têm IDs distintos,
embora compartilhem o ticker. O segundo arquivo propõe **oito atividades** e
zero posições. A cobertura de movimentos é parcial, e
`import_diagnostics.unsupported_events` lista duas linhas para revisão.

## Confira o que acontece ao importar de novo

Após conferir a prévia do exemplo, grave apenas na cópia temporária.

```sh
importar_b3 "$posicoes" --write
importar_b3 "$movimentos" --write
importar_b3 "$movimentos" --dry-run
```

A última prévia mostra **zero criações e oito atividades sem alteração**
(`noop`). As duas compras idênticas do arquivo continuam como duas operações
distintas. Outro arquivo com movimentações anônimas sobrepostas pode bloquear a
gravação com `AMBIGUOUS_IMPORT_IDENTITY`. Nesse caso, compare as linhas com o
extrato original e siga a [revisão de identidade](../reference/import-diagnostics.md#reviewed-recovery).

## Revise a identidade antes de juntar outras fontes

Na aba de movimentação, a instituição identifica a origem. A vinculação a uma
conta exige evidência adicional. Mesmo quando a posição informa `Conta`, confira
a correspondência com a sua conta de destino antes de combinar arquivos de
outra fonte. Se ambos trouxerem o mesmo ativo, escolha uma fonte por posição e
use a outra para conferência enquanto a identidade estiver em dúvida.

A [junção por identidade](../explanation/cross-importer-dedup.md) exige chave
canônica compartilhada, a mesma conta confirmada e um único registro candidato.
Para reconciliar quantidades, confirme também o período, as datas relevantes e a
base de negociação ou de liquidação conforme a
[referência do importador](../../plugins/b3-consolidado-mensal/README.md).
Com os eventos gravados, veja como [conferir os dividendos recebidos](conferir-dividendos-recebidos.md).

Confira também [desdobramentos e grupamentos](desdobramento-e-grupamento-de-acoes.md) e [compare os pesos da carteira com suas metas](rebalanceamento-de-carteira.md).
