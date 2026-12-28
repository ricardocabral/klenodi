# Conferir extratos do Tesouro Direto e da B3

Use o extrato do Selic para investigar diferenças de posição ou de movimentação
em títulos do Tesouro Direto. Para importar dados no Klenodi, use a planilha
Excel compatível com o [importador da B3](../../plugins/b3-consolidado-mensal/README.md).

## Escolha o extrato para a dúvida

Acesse o [Extrato de cliente do Selic](https://selic.bcb.gov.br/extratoselic/)
pelo Banco Central e autentique-se no portal.

- **Quantos títulos eu tinha em uma data?** Consulte a custódia e compare com a
  aba `Posição - Tesouro Direto` do relatório mensal da B3. O Banco Central
  documenta a opção de gerar o extrato de custódia em PDF. O valor financeiro
  nesse extrato é indicativo. [FAQ do Banco Central](https://www.bcb.gov.br/meubc/faqs/p/quais-informacoes-constam-no-extrato-do-tesouro-direto-e-selic)
- **Que operação explica uma mudança na posição?** Consulte a movimentação e
  compare com o Excel de `Movimentação` da B3. A consulta do Selic informa a
  entrada ou saída do título, a parte envolvida, a quantidade, o preço unitário
  e o valor financeiro. [Anúncio do Tesouro Direto](https://www.tesourodireto.com.br/w/extrato-de-cliente-do-selic-na-internet-passa-a-exibir-movimenta%C3%A7%C3%B5es-do-tesouro-direto-e-fica-compat%C3%ADvel-com-dispositivos-m%C3%B3veis-1-1-1)

## Confira as diferenças antes de alterar a carteira

1. Use a mesma data de referência para comparar posições. Para movimentações,
   use o mesmo intervalo e confirme a que cada data se refere. Compare por
   título, vencimento e instituição, dentro do escopo de conta que puder
   verificar. Comece pela quantidade e compare valores somente quando ambos
   os relatórios usarem a mesma base.
2. Rode a [prévia de importação](import-a-statement.md#dry-run-an-import) com o
   arquivo da B3. Para cada divergência, confira o documento de origem e
   registre localmente o que falta comprovar. Trate uma linha do Selic que
   confirma uma operação já registrada como evidência da mesma operação.
3. Quando a diferença exigir uma alteração e houver evidência suficiente,
   siga o fluxo de [revisão de importações](../reference/reviewed-imports.md) ou
   de [correção de atividades](enter-and-correct-activities.md). Preserve o
   vínculo com a observação original e mantenha campos ou identidades incertos
   pendentes de revisão.

O formato de arquivo do extrato de movimentação do Selic segue sem validação
para importação automática. A consulta acima serve para conferência manual.
