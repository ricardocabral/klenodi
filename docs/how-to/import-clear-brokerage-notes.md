# Como importar uma nota de corretagem da Clear no Klenodi

Use o plugin `clear-brokerage-notes` para conferir compras, vendas e custos de
uma nota Bovespa da Clear no seu computador. Ele lê um PDF de uma página com
texto selecionável, registra as linhas da nota como evidência da origem e
mantém as posições e movimentações da carteira como estão.

## 1. Obtenha a nota Bovespa

No app da Clear, procure **Explorar → Serviços → Notas de corretagem** e
selecione o período. Consulte o [manual do app Clear](https://portal-rs.xpi.com.br/arquivos/Manual_APP_Clear.pdf#page=68)
para localizar a opção. Use uma nota Bovespa de uma página com negócios à
vista, cabeçalho da Clear e as seções **Negócios realizados** e **Resumo
Financeiro**. PDFs digitalizados, protegidos por senha, notas BM&F e notas de
mais de uma página ficam fora deste perfil.

Para praticar sem usar uma conta ou arquivo pessoal, use a
[nota de corretagem fictícia em PDF](https://raw.githubusercontent.com/ricardocabral/klenodi/main/plugins/clear-brokerage-notes/fixtures/spot-note/synthetic-note.pdf)
incluída no repositório. Instale o Klenodi conforme o
[tutorial da primeira carteira](../tutorials/first-portfolio.md) e verifique se
o comando `pdftotext -v`, do Poppler, está disponível.

## 2. Simule a importação

Na raiz do repositório, prepare uma cópia temporária da carteira fictícia e
execute a prévia:

```sh
workspace=$(mktemp -d)
cp data-sample/portfolio.json "$workspace/portfolio.json"
note=plugins/clear-brokerage-notes/fixtures/spot-note/synthetic-note.pdf

uv run --offline --no-sync klenodi import-statement \
  --data-dir "$workspace" \
  --plugins-dir plugins \
  --plugin clear-brokerage-notes \
  --input "$note" \
  --dry-run
```

Na prévia, `preflight.ok` deve ser `true` e
`dry_run_diff.summary.statement_observations` deve mostrar `create: 1`,
`update: 0` e `noop: 0`. A prévia deixa a carteira e o log intactos. Ela mostra
o plano de importação, enquanto o próximo passo mostra os valores extraídos.

## 3. Confira os negócios e o resumo financeiro

Leia as observações do plugin antes de gravar na carteira:

```sh
uv run --offline --no-sync python - "$note" <<'PY'
import json
import sys

from klenodi.plugin_engine.pipeline import run_import_pipeline

result = run_import_pipeline("clear-brokerage-notes", "plugins", sys.argv[1])
print(json.dumps(result["statement_observations"], ensure_ascii=False, indent=2))
PY
```

Use a referência `source_ref` para localizar cada linha na extração local
`pdftotext -layout -enc UTF-8 "$note" -`. O exemplo fictício tem o seguinte
resultado:

| Campo na nota | Valor reportado |
| --- | ---: |
| Compras à vista | R$ 366,10 em duas execuções de R$ 183,05 |
| Vendas à vista | R$ 168,72 em uma execução |
| Valor líquido das operações | R$ 197,38 de débito |
| Líquido para 13/05/2026 | R$ 198,19 de débito |

O plugin bloqueia divergências entre os totais de compra e venda e as linhas
quando todas as execuções são reconhecidas. Uma nota com outros mercados pode
ser parcialmente lida. Nesse caso, veja `import_diagnostics.unsupported_events`
na prévia e confira os totais diretamente no PDF. Custos e líquido são
observações da nota inteira. Para vinculá-los a uma execução é preciso ter
evidência adicional.

## 4. Salve a observação revisada

Depois da conferência, repita o comando do passo 2 com `--write` no lugar de
`--dry-run`. Encontre as linhas em `statement_observations` no
`portfolio.json`. Se você usar sua nota, indique sua própria carteira e um
nome de arquivo sem dados pessoais. O log local registra o caminho de entrada.
Guarde o PDF original para poder conferir a referência e o SHA-256 da fonte.

Reimportar o mesmo arquivo mantém uma única observação. Se outra versão da
mesma nota entrar em conflito, a gravação é bloqueada para revisão. Use a nota
como evidência do negócio individual e o
[extrato de movimentação da B3](../../plugins/b3-consolidado-mensal/README.md)
como fonte dos movimentos reportados pela depositária. Datas, contas e valores
de cada fonte precisam ser conferidos antes de vinculá-los.

Consulte os [formatos e limites do plugin](../../plugins/clear-brokerage-notes/README.md).

Para outras instituições, consulte os [perfis de XP, Nubank, Inter e Rico](import-notas-de-corretagem.md).
