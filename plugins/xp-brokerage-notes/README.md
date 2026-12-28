# Notas de corretagem da XP

Importa observações da nota Bovespa de uma página no perfil Sinacor. O
cabeçalho deve identificar a corretora como **XP INVESTIMENTOS**. O perfil exige
código de cliente, número da nota, data do pregão, negócios à vista ou no
mercado fracionário e resumo financeiro com o líquido a liquidar.

No portal, abra **Minha Conta → Notas de Negociação** e selecione a versão B3/Sinacor. O portal também pode oferecer o formato próprio da XP. [Guia da XP](https://web.xpi.com.br/xp/documentos/guia-xp-ir/#page=6), [referência dos formatos de exportação](https://github.com/cvscarlos/Leitor-De-Notas/blob/main/docs/nota-corretagem/xp-formato-de-nota-suportado-pelo-leitor.md).

## Experimente com um PDF fictício

Use a pasta `plugins/` completa do repositório. Os importadores usam o
mesmo leitor Sinacor incluído em `plugins/_shared/`. Instale o Poppler e
confirme que `pdftotext -v` funciona. Para conferir a extração ou executar
o importador sem Poppler, use um `.txt` em UTF-8 obtido com
`pdftotext -layout -enc UTF-8`.

```sh
uv run --offline --no-sync klenodi import-statement \
  --plugins-dir plugins \
  --plugin xp-brokerage-notes \
  --input plugins/xp-brokerage-notes/fixtures/spot-note/synthetic-note.pdf \
  --portfolio data-sample/portfolio.json \
  --dry-run
```

O [guia de importação](../../docs/how-to/import-notas-de-corretagem.md)
mostra como conferir os valores, gravar na sua carteira e revisar conflitos
entre versões de uma nota.

## Evidências e limites

- A observação identifica a data do pregão. Cada compra ou venda registra
  descrição reportada, mercado, quantidade, preço, valor bruto, indicação de
  débito ou crédito e código de observação. A descrição é preservada mesmo quando o título vem sem ticker.
- O resumo guarda os valores identificados na nota, como taxa de liquidação,
  registro, emolumentos, custos operacionais, IRRF e líquido. A data de
  liquidação é registrada quando informada. Esses valores ficam no nível da
  nota, sem rateio por execução.
- A observação guarda o SHA-256 e a referência à linha extraída. O código de
  cliente participa da identidade da nota, sem ser copiado para a observação.
  A gravação mantém as posições, movimentações e lotes da carteira. O log local
  registra o caminho do arquivo de entrada.
- PDFs protegidos por senha, digitalizações, várias páginas, outros layouts,
  mercados derivativos, operações a termo, repasses por agente qualificado e
  notas mistas ficam fora do perfil implementado. Rótulos desconhecidos em linhas com
  valores monetários no resumo financeiro também bloqueiam a importação. Os exemplos e testes usam
  documentos sintéticos. A compatibilidade com demais versões emitidas pela
  corretora depende de amostras adicionais.
