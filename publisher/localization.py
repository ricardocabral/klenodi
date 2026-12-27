"""Languages for authored pages that differ from the English handbook."""

NOTE_ISSUERS = {
    "xp-brokerage-notes": "XP",
    "inter-brokerage-notes": "Inter",
    "nubank-brokerage-notes": "Nubank",
    "rico-brokerage-notes": "Rico",
}

PORTUGUESE_PAGES = {
    "/docs/how-to/calendario-de-proventos/",
    "/docs/how-to/compare-tesouro-direto-statements/",
    "/docs/how-to/conferir-dividendos-recebidos/",
    "/docs/how-to/consolidar-carteira-b3/",
    "/docs/how-to/importar-extrato-b3/",
    "/docs/how-to/import-clear-brokerage-notes/",
    "/docs/how-to/import-notas-de-corretagem/",
    "/docs/how-to/desdobramento-e-grupamento-de-acoes/",
    "/docs/how-to/rebalanceamento-de-carteira/",
    *(f"/plugins/{name}/" for name in NOTE_ISSUERS),
    "/plugins/b3-consolidado-mensal/",
    "/plugins/clear-brokerage-notes/",
}


def language(url: str) -> str:
    return "pt-BR" if url in PORTUGUESE_PAGES else "en"
