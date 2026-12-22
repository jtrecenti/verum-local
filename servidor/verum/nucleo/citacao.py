"""Confere a citação que o modelo deu para um valor extraído.

A conferência roda deste lado, sobre o texto guardado, e o modelo não participa
dela. O que dá para provar: o trecho citado existe no documento e está na página
que o modelo afirmou. O que não dá: que o trecho *sustenta* o valor. Esse
julgamento continua humano; o que se elimina aqui é a citação inventada.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from verum.nucleo.revisao import e_explicacao

MARCADOR = re.compile(r"\[página (\d+)\]")

# Trecho curto demais não prova nada: "de" aparece em qualquer processo. O
# modelo é instruído a citar uma frase; isto é a rede para quando ele não cita.
MINIMO_DE_CARACTERES = 12


@dataclass(frozen=True)
class Conferencia:
    confere: bool
    motivo: str = ""
    """Vazio quando confere. Quando não, diz o que falhou — a tela mostra."""

    pagina_encontrada: int | None = None
    """Onde o trecho está de fato, quando ele existe mas a página não bate."""


def _normalizar(texto: str) -> str:
    """Tira acento, caixa e espaço sobrando; o resto fica.

    Acento sai porque o OCR erra acento com frequência, e reprovar uma citação
    correta por causa de um "e" sem crase treina quem usa a ignorar o aviso.
    """
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sem_acento).strip().casefold()


def conferir(texto: str, trecho: str | None, pagina: int | None) -> Conferencia:
    """O trecho existe no texto, e está na página afirmada?

    ``pagina=None`` é legítimo: documento cujo OCR é anterior aos marcadores não
    tem como ser citado por página, e aí só o trecho é conferido. Melhor isso do
    que uma página adivinhada.
    """
    if not trecho or not trecho.strip():
        return Conferencia(False, "o modelo não citou nenhum trecho")
    if len(trecho.strip()) < MINIMO_DE_CARACTERES:
        return Conferencia(False, "o trecho citado é curto demais para conferir")

    alvo = _normalizar(trecho)
    corpo = _normalizar(texto or "")
    posicao = corpo.find(alvo)
    if posicao < 0:
        return Conferencia(False, "o trecho citado não existe no texto do documento")

    if pagina is None:
        return Conferencia(True)

    encontrada = _pagina_em(texto, trecho)
    if encontrada is None:
        return Conferencia(
            False,
            "o texto deste documento não tem marcadores de página; "
            "a página citada não pode ser conferida",
        )
    if encontrada != pagina:
        return Conferencia(
            False,
            f"o trecho está na página {encontrada}, e não na {pagina}",
            pagina_encontrada=encontrada,
        )
    return Conferencia(True)


def _pagina_em(texto: str, trecho: str) -> int | None:
    """O número do marcador mais próximo ANTES do trecho, no texto original.

    Busca no texto cru, e não no normalizado, porque as posições precisam
    corresponder às dos marcadores. Quando a busca crua falha (acento, espaço),
    cai para uma varredura por página, que é mais lenta e sempre funciona.
    """
    posicao = texto.find(trecho.strip())
    if posicao >= 0:
        marcadores = [m for m in MARCADOR.finditer(texto) if m.start() < posicao]
        return int(marcadores[-1].group(1)) if marcadores else None

    alvo = _normalizar(trecho)
    atual: int | None = None
    inicio = 0
    for m in MARCADOR.finditer(texto):
        if atual is not None and alvo in _normalizar(texto[inicio : m.start()]):
            return atual
        atual = int(m.group(1))
        inicio = m.end()
    if atual is not None and alvo in _normalizar(texto[inicio:]):
        return atual
    return None


def conferir_saida(saida: object, texto: str) -> tuple[int, int]:
    """Grava ``conferido`` em cada explicação da saída. Devolve ``(conferidas, total)``."""
    ok = total = 0
    if isinstance(saida, list):
        for item in saida:
            a, b = conferir_saida(item, texto)
            ok, total = ok + a, total + b
    elif isinstance(saida, dict):
        for nome, valor in saida.items():
            if e_explicacao(nome) and isinstance(valor, dict):
                c = conferir(texto, valor.get("trecho"), valor.get("pagina"))
                valor["conferido"] = c.confere
                valor["conferencia"] = c.motivo
                if c.pagina_encontrada:
                    valor["pagina_encontrada"] = c.pagina_encontrada
                ok, total = ok + c.confere, total + 1
            else:
                a, b = conferir_saida(valor, texto)
                ok, total = ok + a, total + b
    return ok, total
