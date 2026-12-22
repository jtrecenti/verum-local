"""Corta o texto para caber na janela do modelo, e diz quanto ficou de fora.

O corte mantém o começo do documento. O fim é onde costumam estar sentença e laudos,
então cortar em silêncio seria grave: ``Corte`` carrega quanto entrou e quanto havia,
a extração grava os dois e a tela avisa.
"""

from __future__ import annotations

from dataclasses import dataclass

# Medido no Verum AI 3.0 com processos do PJe, cheios de números e cabeçalhos.
# Conservador de propósito: errar para baixo custa texto, para cima custa a chamada.
CARACTERES_POR_TOKEN = 2.3


@dataclass(frozen=True)
class Corte:
    texto: str
    usados: int
    totais: int

    @property
    def cortado(self) -> bool:
        return self.usados < self.totais


def cortar(texto: str, *, janela: int, reserva: int = 0) -> Corte:
    """``janela`` e ``reserva`` em tokens; a reserva é o que instruções e esquema gastam."""
    disponivel = janela - reserva
    if disponivel <= 0:
        raise ValueError(
            f"O dicionário sozinho ocupa a janela do modelo ({janela:,} tokens). "
            "Divida o dicionário ou use um modelo com janela maior."
        )
    limite = int(disponivel * CARACTERES_POR_TOKEN)
    if len(texto) <= limite:
        return Corte(texto, len(texto), len(texto))
    pedaco = texto[:limite]
    quebra = pedaco.rfind("\n")  # não entrega ao modelo uma frase partida ao meio
    if quebra > limite // 2:
        pedaco = pedaco[:quebra]
    return Corte(pedaco, len(pedaco), len(texto))
