# Como importar notas de corretagem da XP, Nubank, Inter e Rico

Use os plugins de notas Bovespa para conferir os negócios executados e os
valores de liquidação da nota. Cada importação cria uma observação vinculada
ao arquivo local. As posições, movimentações e lotes da carteira permanecem
como estavam.

## Obtenha o PDF da nota

| Corretora e PDF fictício | Plugin | Onde obter a nota |
| --- | --- | --- |
| [XP](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/xp-brokerage-notes/fixtures/spot-note/synthetic-note.pdf) | [`xp-brokerage-notes`](../../plugins/xp-brokerage-notes/README.md) | No portal da XP, abra **Minha Conta → Notas de Negociação** e escolha a nota B3/Sinacor. [Guia da XP](https://web.xpi.com.br/xp/documentos/guia-xp-ir/#page=6) |
| [Nubank](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/nubank-brokerage-notes/fixtures/spot-note/synthetic-note.pdf) | [`nubank-brokerage-notes`](../../plugins/nubank-brokerage-notes/README.md) | Solicite a nota **no padrão Sinacor** pelo atendimento oficial. Informe a data do pregão. [Instruções do Nubank](https://blog.nubank.com.br/nota-de-corretagem/) |
| [Inter](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/inter-brokerage-notes/fixtures/spot-note/synthetic-note.pdf) | [`inter-brokerage-notes`](../../plugins/inter-brokerage-notes/README.md) | Em **Renda Variável → Notas de Corretagem**, selecione o período e baixe o PDF da nota Bovespa. [Instruções do Inter](https://blog.inter.co/novidades-para-investidores) |
| [Rico](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/rico-brokerage-notes/fixtures/spot-note/synthetic-note.pdf) | [`rico-brokerage-notes`](../../plugins/rico-brokerage-notes/README.md) | No portal da Rico, procure **Notas de Negociação** na seção **Minha Conta** e baixe a nota Bovespa. [Instruções da Rico](https://riconnect.rico.com.vc/blog/corretagem-como-funciona/) |

Escolha uma nota Sinacor de uma página, com texto selecionável, código de
cliente, número da nota, data do pregão, tabela **Negócios realizados** e
**Resumo dos Negócios / Resumo Financeiro**. O perfil aceita somente compras e
vendas à vista ou do mercado fracionário na Bovespa. Os importadores recusam
arquivos digitalizados, PDFs protegidos por senha, notas de múltiplas páginas,
notas mistas com outros mercados e layouts diferentes. O PDF padrão baixado
pelo app do Nubank usa outro layout. As verificações de importação usam PDF e
texto sintéticos, sem validação com arquivos de clientes.

## Simule a importação

Instale o Klenodi conforme o [tutorial da primeira carteira](../tutorials/first-portfolio.md).
Na raiz do repositório, verifique o Poppler com `pdftotext -v`. Em seguida,
prepare uma cópia temporária da carteira de exemplo e use o PDF fictício da
XP. Para experimentar outra corretora, troque o valor de `broker`.

```sh
workspace=$(mktemp -d)
cp data-sample/portfolio.json "$workspace/portfolio.json"
broker=xp-brokerage-notes
note="plugins/$broker/fixtures/spot-note/synthetic-note.pdf"

uv run --offline --no-sync klenodi import-statement \
  --data-dir "$workspace" \
  --plugins-dir plugins \
  --plugin "$broker" \
  --input "$note" \
  --dry-run
```

Em `dry_run_diff.summary.statement_observations`, uma nota nova aparece como
`create: 1`. A prévia informa se é possível gravar a observação sem alterar
a carteira durante a conferência.

## Confira os negócios e os valores da nota

Para ler os valores antes de gravar no JSON da carteira, execute o importador
em modo de leitura com o mesmo plugin e arquivo.

```sh
uv run --offline --no-sync python - "$broker" "$note" <<'PY'
import json
import sys

from klenodi.plugin_engine.pipeline import run_import_pipeline

result = run_import_pipeline(sys.argv[1], "plugins", sys.argv[2])
print(json.dumps(result["statement_observations"], ensure_ascii=False, indent=2))
PY
```

Confira a data, o lado, a descrição do ativo, a quantidade, o preço e o valor
bruto de cada negócio. O campo `source_ref` identifica a página
e a linha da extração de texto. Use `pdftotext -layout -enc UTF-8 "$note" -`
para localizar essas linhas. Compare o resumo com as taxas, os impostos e o
líquido reportado da nota inteira. Uma mesma compra pode aparecer em várias
linhas de execução. O plugin registra os preços executados e os custos da
nota, sem estimar custos por negócio.

| PDF fictício | Negócios | Líquido reportado |
| --- | ---: | --- |
| XP | 3 | R$ 146,75 de crédito em 30/03/2026 |
| Nubank | 1 | R$ 497,52 de débito em 16/04/2026 |
| Inter | 2 | R$ 339,02 de débito em 11/05/2026 |
| Rico | 2 | R$ 261,87 de crédito em 25/06/2026 |

## Grave a observação conferida

Repita a importação com `--write` no lugar de `--dry-run`. Encontre os dados
em `statement_observations` no `portfolio.json`. Para uma nota sua, use o
caminho da sua carteira e guarde o PDF original para conferir o SHA-256 e as
referências de linha. O log local do Klenodi registra o caminho de entrada.
Use um nome de arquivo sem dados pessoais.

Reimportar os mesmos bytes preserva uma única observação. Um arquivo
diferente com a mesma corretora, código de cliente, número da nota e data
do pregão causa conflito e pede revisão. O SHA-256 também muda quando a nota
é extraída para `.txt`, então escolha o PDF original para gravação e use a
extração como apoio à conferência. Para posições ou movimentações,
consulte o [guia de consolidação com dados da B3](consolidar-carteira-b3.md).
