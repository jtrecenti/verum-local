"""Provedor de mentira, para conhecer o Verum sem chave e sem gastar.

Não é IA: procura linhas "Rótulo: valor" cujo rótulo se pareça com o nome do campo.
Funciona nos documentos de exemplo e quase em mais nada, e a tela diz isso. É também
o que os testes de ponta a ponta usam, porque responde sempre igual.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from verum.chaves import Credencial
from verum.nucleo.citacao import MARCADOR
from verum.nucleo.revisao import SUFIXO_DA_EXPLICACAO, e_explicacao, lista_de_objetos, tipo_de
from verum.provedores.base import Pedido, Resposta

_LINHA = re.compile(r"^\s*([^:\n]{2,60}):\s+(\S.*)$")
_IGNORAR = {"de", "do", "da", "dos", "das", "o", "a", "e", "em", "no", "na"}


def _palavras(s: str) -> list[str]:
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return [p.rstrip("s") for p in re.findall(r"[a-z0-9]+", s.lower()) if p not in _IGNORAR]


def _linhas(texto: str) -> list[dict]:
    pagina, saida = None, []
    for bruta in texto.splitlines():
        if m := MARCADOR.search(bruta):
            pagina = int(m[1])
        elif m := _LINHA.match(bruta):
            saida.append({"rotulo": _palavras(m[1]), "valor": m[2].strip().rstrip("."),
                          "trecho": bruta.strip(), "pagina": pagina})
    return saida


def _achar(nome: str, linhas: list[dict]) -> dict | None:
    alvo = set(_palavras(nome))
    melhor, nota = None, 0.0
    for linha in linhas:
        rotulo = set(linha["rotulo"])
        comum = len(alvo & rotulo) / max(len(alvo | rotulo), 1)
        if comum > nota:
            melhor, nota = linha, comum
    return melhor if nota >= 0.5 else None


def _objeto(esquema: dict, linhas: list[dict]) -> dict[str, Any]:
    saida: dict[str, Any] = {}
    for nome, campo in (esquema.get("properties") or {}).items():
        if e_explicacao(nome):
            continue
        if lista_de_objetos(campo):
            inicios = [i for i, x in enumerate(linhas) if x["rotulo"][:1] == _palavras(nome)[:1]]
            fins = [*inicios[1:], (inicios[-1] + len(campo["items"]["properties"])) if inicios else 0]
            itens = []
            for i, f in zip(inicios, fins, strict=True):
                trecho = [{**linhas[i], "rotulo": ["nome"]}, *linhas[i + 1 : f]]
                itens.append(_objeto(campo["items"], trecho))
            saida[nome] = itens
        elif tipo_de(campo) == "object":
            saida[nome] = _objeto(campo, linhas)
        else:
            achada = _achar(nome, linhas)
            saida[nome] = achada["valor"] if achada else None
            if achada and nome + SUFIXO_DA_EXPLICACAO in esquema["properties"]:
                saida[nome + SUFIXO_DA_EXPLICACAO] = {
                    "pagina": achada["pagina"], "trecho": achada["trecho"],
                }
    return saida


def chamar(p: Pedido, c: Credencial) -> Resposta:
    return Resposta(_objeto(p.esquema, _linhas(p.mensagem)), len(p.mensagem) // 4, 200)


def listar(c: Credencial) -> list[str]:
    return ["demonstracao"]
