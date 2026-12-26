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
from functools import lru_cache

from verum.nucleo.revisao import e_explicacao

MARCADOR = re.compile(r"\[página (\d+)\]")

# Trecho curto demais não prova nada: "de" aparece em qualquer processo. O
# modelo é instruído a citar uma frase; isto é a rede para quando ele não cita.
MINIMO_DE_CARACTERES = 12
MINIMO_PARA_PROCURAR = 40
"""Letras e números. Página com menos que isso é imagem, ou só um carimbo."""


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
    corpo, paginas = _partes(texto or "")
    if alvo not in corpo:
        return Conferencia(False, "o trecho citado não existe no texto do documento")
    if pagina is None:
        return Conferencia(True)
    if not paginas:
        return Conferencia(
            False,
            "o texto deste documento não tem marcadores de página; "
            "a página citada não pode ser conferida",
        )
    achadas = [n for n, t in paginas.items() if alvo in t]
    if not achadas:  # a frase começa numa página e termina na outra: valem as duas
        achadas = [n for n in paginas for m in (n - 1, n)
                   if alvo in f"{paginas.get(m, '')} {paginas.get(m + 1, '')}"]
    if pagina in achadas:
        return Conferencia(True)
    if not achadas:
        return Conferencia(False, "o trecho citado não está inteiro em nenhuma página")
    return Conferencia(
        False, f"o trecho está na página {achadas[0]}, e não na {pagina}",
        pagina_encontrada=achadas[0],
    )


@lru_cache(maxsize=2)
def _partes(texto: str) -> tuple[str, dict[int, str]]:
    """O texto normalizado, corrido e por página. Guardado porque um dicionário grande
    faz centenas de perguntas ao mesmo processo de mil páginas."""
    pedacos = MARCADOR.split(texto)
    paginas = {int(n): _normalizar(t) for n, t in zip(pedacos[1::2], pedacos[2::2], strict=True)}
    return " ".join(filter(None, [_normalizar(pedacos[0]), *paginas.values()])), paginas


def _em_branco(texto: str, pagina: int | None) -> bool:
    """A página citada (ou alguma, se ela não disse qual) não tem texto deste lado?"""
    paginas = _partes(texto or "")[1]
    olhar = paginas.values() if pagina not in paginas else [paginas[pagina]]
    return any(sum(c.isalnum() for c in t) < MINIMO_PARA_PROCURAR for t in olhar)


def conferir_saida(saida: object, texto: str, original: bool = False) -> tuple[int, int]:
    """Grava ``conferido`` em cada explicação da saída. Devolve ``(conferidas, total)``.

    ``original``: o modelo leu o PDF. Citação de página que aqui é só imagem não pode ser
    acusada de falsa: ela leva ``sem_texto``, e a tela pede para olhar a página.
    """
    ok = total = 0
    if isinstance(saida, list):
        for item in saida:
            a, b = conferir_saida(item, texto, original)
            ok, total = ok + a, total + b
    elif isinstance(saida, dict):
        for nome, valor in saida.items():
            if e_explicacao(nome) and isinstance(valor, dict):
                c = conferir(texto, valor.get("trecho"), valor.get("pagina"))
                valor["conferido"] = c.confere
                valor["conferencia"] = c.motivo
                if (original and not c.confere and not c.pagina_encontrada and valor.get("trecho")
                        and _em_branco(texto, valor.get("pagina"))):
                    valor["sem_texto"] = True
                    valor["conferencia"] = "esta página é só imagem e não passou pelo OCR"
                if c.pagina_encontrada:
                    valor["pagina_encontrada"] = c.pagina_encontrada
                ok, total = ok + c.confere, total + 1
            else:
                a, b = conferir_saida(valor, texto, original)
                ok, total = ok + a, total + b
    return ok, total
