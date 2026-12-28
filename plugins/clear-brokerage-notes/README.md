# Notas de corretagem da Clear

Importa evidências da nota de negociação Bovespa da Clear. O perfil aceita uma
nota de uma página com texto selecionável, cabeçalho da Clear, negócios à vista e
resumo financeiro. Requer o `pdftotext` do Poppler para ler PDFs. Para auditoria
da extração, também aceita um `.txt` UTF-8 gerado com `pdftotext -layout`.

O [guia de importação da Clear](../../docs/how-to/import-clear-brokerage-notes.md)
mostra como conferir cada negócio e os totais antes de salvar a observação.

## Baixar e importar

O [guia de importação da nota da Clear](../../docs/how-to/import-clear-brokerage-notes.md)
mostra onde obter a nota Bovespa e como conferir os valores extraídos antes de
gravar. O comando registra o caminho de entrada no log local.

Faça uma prévia com o PDF sintético incluído no repositório:

```sh
uv run klenodi import-statement \
  --plugin clear-brokerage-notes \
  --plugins-dir plugins \
  --input plugins/clear-brokerage-notes/fixtures/spot-note/synthetic-note.pdf \
  --portfolio data-sample/portfolio.json \
  --dry-run
```

Veja a contagem `statement_observations` na prévia. Para sua nota, indique o
PDF original e sua carteira. Depois de revisar a prévia, execute com `--write`
no lugar de `--dry-run`. As seções e respectivas linhas podem ser lidas em
`statement_observations` no JSON da carteira. Guarde o PDF original localmente
para conferir o SHA-256 e localizar as linhas via `pdftotext -layout`. A
observação guarda o digest do arquivo e omite o caminho e os dados cadastrais.

## Evidências e limites

- A seção **Negócios realizados** preserva o dia do pregão, compra ou venda,
  descrição do ativo, quantidade, preço, valor bruto e código de observação de
  cada execução à vista. Linhas idênticas continuam separadas. O nome do título
  é copiado da tabela e pode vir sem ticker.
- O **Resumo Financeiro** preserva valores reportados como taxa de liquidação,
  taxa de registro, emolumentos, total de custos e líquido da nota. O dia de
  liquidação é registrado quando aparece ao lado do líquido. Esses valores
  descrevem a nota inteira. Tarifas e impostos por execução exigem evidência
  adicional. O valor líquido da nota indica o valor a liquidar.
- A importação guarda observações para comparar com a B3 e revisar separadamente.
  Ela preserva posições, atividades e lotes da carteira. O código de cliente
  contribui para a identidade da nota sem entrar como vínculo a uma conta na
  carteira. O mesmo arquivo mantém uma única observação. Se os bytes mudarem
  para a mesma identidade, a importação bloqueia a substituição para revisão.
- Uma nota mista guarda operações à vista reconhecidas e sinaliza linhas de
  outros mercados ou do agente qualificado. Quando todas as execuções foram
  reconhecidas, as somas de compras e vendas precisam bater com o resumo. A
  leitura aceita o cabeçalho de colunas em uma linha ou com a quebra entre
  `Obs.` e `(*)`. Notas BM&F, PDFs digitalizados, arquivos protegidos por senha
  e notas de múltiplas páginas ficam fora do perfil.

O layout da Clear foi conferido no manual e em uma
[extração pública com dados mascarados](https://www.fulljoin.com.br/posts/2020-06-17-leitura-de-notas-de-corretagem/).
A [nota didática da XP](https://portal-rs.xpi.com.br/arquivos/Nova%20-%20Conhe%C3%A7a%20a%20nota%20de%20corretagem%20Bovespa%20vnova.pdf)
documenta colunas semelhantes. A validação de um PDF de emissão da XP ainda é
necessária para ampliar o suporte. Os arquivos versionados deste plugin são
inteiramente sintéticos.
