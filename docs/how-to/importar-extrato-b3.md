# Como baixar e importar o extrato da B3

Use o arquivo Excel da Área do Investidor da B3 para importar posições ou
movimentações de investimentos no Klenodi. Depois de baixar o arquivo, a prévia
e a importação rodam localmente. Use o arquivo da sua própria conta apenas na
sua máquina.

## Baixe o arquivo em Excel

1. Entre na [Área do Investidor da B3](https://www.investidor.b3.com.br/).
2. Para **posições**, abra **Relatórios → Relatório Consolidado**, escolha a
   opção mensal e selecione o mês que quer registrar.
3. Para **movimentações**, abra **Extratos → Movimentação**. Escolha o período
   e as instituições que quer revisar, e confira os filtros antes de baixar.
4. Baixe em **Excel (.xlsx)**. Guarde o arquivo com as abas e os nomes originais.

Se o portal oferecer vários tipos de relatório, use o consolidado mensal com
abas de posição ou o arquivo com a aba `Movimentação`. Consulte o [guia oficial
da B3](https://borainvestir.b3.com.br/objetivos-financeiros/organizar-as-contas/o-que-e-a-area-do-investidor-da-b3/)
e a [lista de abas aceitas](../../plugins/b3-consolidado-mensal/README.md#entrada-esperada).
O importador B3 espera XLSX e os perfis descritos nessa lista.

## Confira a prévia

Na raiz do Klenodi, troque `caminho/extrato-b3.xlsx` pelo seu arquivo. Se a sua
carteira estiver em outro diretório, troque `data` também.

```bash
uv run klenodi import-statement \
  --plugin b3-consolidado-mensal \
  --input "caminho/extrato-b3.xlsx" \
  --data-dir data --out-root out \
  --dry-run --reconcile
```

Confira as posições e movimentações encontradas, as mudanças propostas e a
cobertura informada. A aba de posição registra o saldo observado. A de
movimentação usa as datas e as instituições do arquivo. Para confirmar a conta,
as datas de negociação e liquidação ou a completude do histórico, use documentos
que tragam esses dados. Se períodos sobrepostos bloquearem a gravação, siga o
[fluxo de revisão de identidade](../reference/import-diagnostics.md#reviewed-recovery).

### Experimente com dados fictícios

Use a [planilha fictícia em Excel](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/b3-consolidado-mensal/fixtures/movimentacao_minimal/input.xlsx)
em uma cópia temporária da carteira de exemplo:

```sh
scratch=$(mktemp -d)
cp data-sample/portfolio.json "$scratch/portfolio.json"
uv run klenodi import-statement \
  --portfolio "$scratch/portfolio.json" \
  --import-log "$scratch/import_log.jsonl" \
  --out-root "$scratch/out" \
  --plugin b3-consolidado-mensal \
  --input plugins/b3-consolidado-mensal/fixtures/movimentacao_minimal/input.xlsx \
  --dry-run --reconcile
```

A prévia propõe oito novas atividades e nenhuma posição. Em
`import_diagnostics.unsupported_events`, aparecem duas linhas sem suporte.
Você pode conferir os dez casos na [descrição da planilha](../../plugins/b3-consolidado-mensal/fixtures/movimentacao_minimal/README.md).
A prévia deixa o portfólio e o log intactos.

## Grave depois de revisar

```bash
uv run klenodi import-statement \
  --plugin b3-consolidado-mensal \
  --input "caminho/extrato-b3.xlsx" \
  --data-dir data --out-root out \
  --write --reconcile
```

A gravação atualiza a carteira e registra a importação. Abra os resultados de
conciliação para conferir a cobertura, os eventos sem suporte e as divergências
de quantidade antes de usar o histórico para calcular rendimentos ou retorno.

Para posições e movimentações de títulos públicos, veja como [conferir os
extratos do Tesouro Direto e da B3](compare-tesouro-direto-statements.md).
Se você tem investimentos em mais de uma instituição, siga o exemplo de
[consolidação da carteira de duas corretoras](consolidar-carteira-b3.md).
