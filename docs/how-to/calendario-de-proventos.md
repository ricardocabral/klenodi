# Montar um calendário de proventos da carteira

Adicione ao relatório uma agenda com as datas informadas pela BrAPI para ações
e FIIs que constam na carteira. O painel mostra data-com, data ex e pagamento.
O relatório mantém esses dados de mercado em uma seção própria e usa os
extratos importados para mostrar os rendimentos recebidos.

## Salve as respostas da BrAPI

Na raiz do Klenodi, use os códigos dos seus ativos. Este exemplo consulta um
código de ações e um de FIIs disponíveis para demonstração. Use o diretório
onde está seu `portfolio.json` no lugar de `data`, se necessário.

```bash
uv run klenodi connector query --plugin brapi --operation dividends \
  --params '{"symbols":["PETR4"]}' > data/brapi-acoes.json
uv run klenodi connector query --plugin brapi --operation fii-dividends \
  --params '{"symbols":["HGLG11"]}' > data/brapi-fiis.json
```

Essas consultas acessam a rede. Para outros códigos, consulte os [requisitos
de acesso da BrAPI](../../plugins/brapi/README.md#authentication-and-limits).
Confira se as respostas incluem os códigos e as datas esperadas. Você pode
informar `startDate` e `endDate` para pedir um intervalo de pagamentos.

## Abra a agenda no relatório

No `portfolio.json`, acrescente `dividend_calendar_paths` ao bloco
`extensions.rikdom_report`, preservando as preferências existentes:

```json
{
  "extensions": {
    "rikdom_report": {
      "dividend_calendar_paths": ["brapi-acoes.json", "brapi-fiis.json"]
    }
  }
}
```

Os caminhos relativos partem do diretório do `portfolio.json`. O painel inclui
posições com `jurisdiction.country` igual a `BR`, valor de mercado em `BRL`,
código em `identifiers.ticker` e quantidade diferente de zero ou desconhecida.
Use a [importação da B3](importar-extrato-b3.md) ou confira esses campos na sua
carteira com a evidência que você tem.

```bash
uv run klenodi viz --data-dir data --out-root out
```

Abra `out/dashboard.html`, selecione **Português** no menu de idioma e procure
**Calendário de proventos · BrAPI**.
O painel também aparece no relatório detalhado e no modo HTML simplificado.
Os filtros de escopo selecionam as posições atuais, e os filtros de data usam
a data de pagamento ou o prazo publicado. A agenda usa os arquivos salvos e
funciona offline. Para atualizá-la, salve novas respostas e gere o relatório
de novo.

O painel inclui dividendos em dinheiro, JCP e rendimentos com data de pagamento
marcada como verificada pela BrAPI. Datas de referência estimadas ou eventos
sem data verificada ficam fora. Confira direito ao provento, valores e
pagamentos efetivos no seu extrato. [Dividendos da BrAPI](https://brapi.dev/blog/api-dividendos-acoes-fiis-brasil-como-consultar-2026)

Veja também como [conferir os dividendos recebidos em duas corretoras](conferir-dividendos-recebidos.md),
com exemplos de retenção separada e pagamentos em moedas diferentes.
