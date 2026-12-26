"""Modelos sugeridos e preços.

Preço em dólares por milhão de tokens, das páginas oficiais (links em ``FONTES``),
conferidos em ``CONFERIDO_EM``. Preço muda: a pessoa pode corrigir na tela. Modelo fora
daqui funciona do mesmo jeito, com o preço da tabela pública (``precos.py``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from verum import precos as publicos

CONFERIDO_EM = "2026-12-22"
FONTES = {
    "openai": "https://developers.openai.com/api/docs/pricing",
    "anthropic": "https://platform.claude.com/docs/en/about-claude/pricing",
    "gemini": "https://aistudio.google.com/docs/pricing",
}


@dataclass(frozen=True)
class Faixa:
    entrada: float
    saida: float
    acima_de: int = 0
    """A faixa vale para pedidos com mais tokens de entrada que isto, e vale para o
    pedido inteiro, não só para o que passou."""
    desde: date = date.min


@dataclass(frozen=True)
class Modelo:
    provedor: str
    id: str
    nome: str
    janela: int
    """Tokens de entrada, já com folga para a resposta."""
    faixas: tuple[Faixa, ...] = field(default=())
    dica: str = ""


MODELOS = [
    Modelo("openai", "gpt-6-luna", "GPT-6 Luna", 900_000,
           (Faixa(0.10, 0.50), Faixa(0.20, 0.75, 272_000)), "Barato. Bom ponto de partida."),
    Modelo("openai", "gpt-6.1-terra", "GPT-6.1 Terra", 900_000,
           (Faixa(1, 5), Faixa(2, 7.5, 272_000)), "Equilíbrio entre custo e qualidade."),
    Modelo("openai", "gpt-6.2-sol", "GPT-6.2 Sol", 900_000,
           (Faixa(2, 10), Faixa(4, 15, 272_000)), "O mais capaz da OpenAI nesta lista."),
    Modelo("anthropic", "claude-haiku-5-5", "Claude Haiku 5.5", 900_000,
           (Faixa(0.10, 0.50), Faixa(0.50, 2.50, 100_000)), "Barato. Bom ponto de partida."),
    Modelo("anthropic", "claude-sonnet-5-6", "Claude Sonnet 5.6", 900_000,
           (Faixa(2, 10),), "Equilíbrio entre custo e qualidade."),
    Modelo("anthropic", "claude-opus-5-6", "Claude Opus 5.6", 900_000,
           (Faixa(4, 20),), "O mais capaz da Anthropic nesta lista."),
    Modelo("gemini", "gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite", 980_000,
           (Faixa(0.30, 2.50),), "O mais barato do Google nesta lista."),
    Modelo("gemini", "gemini-3.8-flash", "Gemini 3.8 Flash", 980_000,
           (Faixa(0.75, 3.75), Faixa(1.50, 7.50, desde=date(2027, 1, 1))),
           "Preço dobra em 01/01/2027."),
    Modelo("gemini", "gemini-4-hydrogen", "Gemini 4 Hydrogen", 980_000,
           (Faixa(1.50, 7.50),), "O mais novo do Google nesta lista."),
    Modelo("demo", "demonstracao", "Demonstração", 900_000, (Faixa(0, 0),),
           "Simulado, não é IA. Só entende os documentos de exemplo."),
]
_POR_ID = {(m.provedor, m.id): m for m in MODELOS}
JANELA_PADRAO = {"openai": 250_000, "anthropic": 180_000, "gemini": 900_000, "compativel": 32_000}


def modelo(provedor: str, id_: str) -> Modelo | None:
    return _POR_ID.get((provedor, id_))


def janela(provedor: str, id_: str, janelas: dict | None = None) -> int:
    ajustada = (janelas or {}).get(f"{provedor}:{id_}")
    if ajustada:
        return int(ajustada)
    m = modelo(provedor, id_)
    if m:
        return m.janela
    achado = publicos.achar(provedor, id_) or {}
    return achado.get("janela") or JANELA_PADRAO.get(provedor, 100_000)


def faixa(provedor: str, id_: str, tokens: int, quando: date | None = None,
          precos: dict | None = None) -> Faixa | None:
    ajustado = (precos or {}).get(f"{provedor}:{id_}")
    if ajustado:
        return Faixa(float(ajustado["entrada"]), float(ajustado["saida"]))
    m = modelo(provedor, id_)
    if m:
        faixas = m.faixas
    elif achado := publicos.achar(provedor, id_):
        faixas = tuple(Faixa(e, s, acima) for acima, e, s in achado["faixas"])
    else:
        return None
    quando = quando or date.today()
    validas = [f for f in faixas if f.desde <= quando and tokens >= f.acima_de]
    return max(validas, key=lambda f: (f.desde, f.acima_de)) if validas else None


def custo(provedor: str, id_: str, entrada: int, saida: int, quando: date | None = None,
          precos: dict | None = None) -> float | None:
    f = faixa(provedor, id_, entrada, quando, precos)
    return None if f is None else (entrada * f.entrada + saida * f.saida) / 1_000_000
