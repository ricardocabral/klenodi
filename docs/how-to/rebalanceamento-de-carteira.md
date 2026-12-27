# Como identificar desvios de alocação antes de rebalancear a carteira

Compare as posições consolidadas com as metas e faixas da sua política de
investimento. O relatório usa os valores já registrados na carteira, mostra o
desvio em pontos percentuais (p.p.) e indica lacunas de cobertura. A comparação
é descritiva. As decisões de rebalanceamento ficam com você.

## Importe as posições de duas corretoras

Use a raiz do repositório após `make sync`. O exemplo usa o mesmo Excel
fictício do [guia de consolidação de duas corretoras da B3](consolidar-carteira-b3.md).
A carteira inicial tem um único título de R$ 100,36. O Excel de posições
acrescenta duas posições de `ZZZA3`, de R$ 142,60 na Alfa e R$ 57,04 na Beta.
Use o Relatório Consolidado mensal para essa etapa. O Extrato de Movimentação
registra eventos e serve à conferência das quantidades e dos proventos.

```sh
scratch=$(mktemp -d)
exemplo=plugins/allocation-drift-report/examples/b3
cp "$exemplo/portfolio.json" "$scratch/portfolio.json"
: > "$scratch/snapshots.jsonl"
: > "$scratch/fx_rates.jsonl"

importar_posicoes() {
  uv run --offline --no-sync klenodi import-statement \
    --portfolio "$scratch/portfolio.json" \
    --import-log "$scratch/import_log.jsonl" \
    --out-root "$scratch/importacao" --plugins-dir plugins \
    --plugin b3-consolidado-mensal \
    --input data-sample/b3-consolidation/positions.xlsx --reconcile "$1"
}

importar_posicoes --dry-run
```

Confira as duas inclusões na prévia, ambas em `holdings`, com IDs distintos
para o mesmo ticker. Grave as posições na cópia temporária e gere o relatório
com a política fictícia fornecida.

```sh
importar_posicoes --write

uv run --offline --no-sync klenodi viz \
  --plugin allocation-drift-report --plugins-dir plugins \
  --portfolio "$scratch/portfolio.json" --policy "$exemplo/policy.json" \
  --fx-history "$scratch/fx_rates.jsonl" --snapshots "$scratch/snapshots.jsonl" \
  --out "$scratch/relatorio/allocation-drift.html"
```

Abra `allocation-drift.html` na pasta `relatorio` para ver a tabela em inglês.
O arquivo `allocation-drift.json` na mesma pasta contém os valores e o
detalhamento da cobertura. Os dois arquivos funcionam offline.

## Confira os desvios e a cobertura

O relatório valoriza três posições, num total de **R$ 300,00**. A exposição
a ações soma os R$ 199,64 das duas corretoras. O peso observado é o valor
da classe dividido pelo total de posições valorizadas. O desvio é o peso
observado menos a meta.

| Classe no relatório | Valor | Peso observado | Meta | Desvio | Faixa da política | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `stocks` (ações) | R$ 199,64 | 66,55% | 60% | +6,55 p.p. | 50%–65% | Indisponível |
| `debt` (dívida) | R$ 100,36 | 33,45% | 40% | −6,55 p.p. | 30%–50% | Indisponível |

Todas as posições valorizadas têm classificação e meta nesse exemplo. As duas
posições importadas do Excel estão sem data de observação, por isso o relatório
deixa o status das faixas indisponível. Confira o mês de referência no
relatório original.

## Use os dados da sua carteira

1. Use os caminhos da sua carteira e da sua política no comando. Confira se
   `profile.portfolio_id` corresponde a `identity.portfolio_id` na política e
   se as moedas-base coincidem.
2. Revise as posições das duas corretoras e os tipos no catálogo da carteira.
   Em `asset_class`, os nomes dos grupos vêm desse catálogo. Use os mesmos
   identificadores em `strategic_allocation.targets[].bucket` na política.
   As metas e faixas do exemplo são fictícias.
3. Confira a proporção **unclassified** da dimensão selecionada. Ela mantém no
   total o valor que ainda precisa de classificação. Confira também
   **classified without targets**, que identifica grupos conhecidos sem meta.
   Um ativo sem valor ou sem câmbio utilizável aparece em **Excluded holdings**
   e fica fora do total valorizado.
4. O relatório calcula percentuais sobre os dados disponíveis. O status da
   faixa fica indisponível se houver posições excluídas, lacunas de classificação
   na dimensão ou posições sem uma data comum de observação em UTC. Para posições
   em moeda estrangeira, consulte as taxas aplicadas em `holding_valuations` e as
   datas efetivas das taxas em `fx_locks_by_date` no JSON. Se o total valorizado
   for zero, os percentuais e os desvios ficam indisponíveis.

A comparação usa `strategic_allocation` como política estática e considera
somente as posições salvas, entre elas o caixa registrado como posição. Para
detalhes sobre as dimensões, as taxas de câmbio e os artefatos, consulte a
[referência do plugin](../../plugins/allocation-drift-report/README.md).
Para um exemplo em dólar com classificação parcial por região, veja o
[guia em inglês](portfolio-rebalancing-example.md).
