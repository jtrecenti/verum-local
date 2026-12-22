"""Achatar a saída em variáveis revisáveis e aplicar correções de volta.

Cada variável tem dois endereços:

- ``caminho``: onde ela está neste documento, ``vitimas[1].idade``;
- ``chave``: o que ela é no dicionário, ``vitimas[].idade``, igual em todos os
  documentos. É por ela que se mede a acurácia.

A travessia segue o dicionário, e não a saída: variável que o modelo não
preencheu aparece vazia na revisão, em vez de sumir.
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any

SUFIXO_DA_EXPLICACAO = "__explicacao"
"""Campo irmão que diz de onde o modelo tirou o valor: ``{pagina, trecho}``.

Dois sublinhados porque um campo chamado ``algo_explicacao`` é plausível num
dicionário jurídico; ``algo__explicacao`` não é.
"""

_PASSO = re.compile(r"([^.\[\]]+)|\[(\d+)\]")


def e_explicacao(nome: str) -> bool:
    return nome.endswith(SUFIXO_DA_EXPLICACAO)


def variavel_explicada(nome: str) -> str:
    return nome[: -len(SUFIXO_DA_EXPLICACAO)]


def tipo_de(campo: dict) -> str:
    """O tipo do campo, resolvendo ``["integer", "null"]`` de esquemas de fora."""
    t = campo.get("type", "string")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), "string")
    return t


def lista_de_objetos(campo: Any) -> bool:
    return (
        isinstance(campo, dict)
        and tipo_de(campo) == "array"
        and isinstance(campo.get("items"), dict)
        and tipo_de(campo["items"]) == "object"
    )


def achatar(esquema: dict, saida: dict | None) -> list[dict]:
    """As variáveis do documento, na ordem do dicionário."""
    linhas: list[dict] = []

    def andar(no: dict, valores: Any, caminho: str, chave: str, grupo: str, titulo: str) -> None:
        valores = valores if isinstance(valores, dict) else {}
        for nome, campo in (no.get("properties") or {}).items():
            if e_explicacao(nome) or not isinstance(campo, dict):
                continue
            v = valores.get(nome)
            c, k = f"{caminho}{nome}", f"{chave}{nome}"
            if tipo_de(campo) == "object" and not campo.get("enum"):
                andar(campo, v, f"{c}.", f"{k}.", c, campo.get("title") or "")
            elif lista_de_objetos(campo):
                for i, item in enumerate(v if isinstance(v, list) else []):
                    um = campo["items"].get("title") or campo.get("title")
                    andar(campo["items"], item, f"{c}[{i}].", f"{k}[].", f"{c}[{i}]",
                          f"{um} {i + 1}" if um else "")
            else:
                itens = campo.get("items") if tipo_de(campo) == "array" else None
                linhas.append(
                    {
                        "caminho": c,
                        "chave": k,
                        "grupo": grupo,
                        "grupo_titulo": titulo,
                        "variavel": nome,
                        "titulo": campo.get("title") or "",
                        "tipo": "enum" if campo.get("enum") else tipo_de(campo),
                        "opcoes": [
                            o for o in (campo.get("enum") or (itens or {}).get("enum") or []) if o
                        ],
                        "instrucao": str(campo.get("description") or "").strip(),
                        "valor": v,
                        "explicacao": valores.get(nome + SUFIXO_DA_EXPLICACAO) or None,
                    }
                )

    andar(esquema or {}, saida or {}, "", "", "", "")
    return linhas


def aplicar_correcoes(saida: dict | None, correcoes: dict[str, Any]) -> dict:
    """Troca os valores em ``correcoes`` (caminho -> valor), sem mexer no original.

    Caminho que não existe na saída é ignorado: correção de um dicionário antigo
    não pode criar coluna que o dicionário atual não descreve.
    """
    nova = deepcopy(saida or {})
    for caminho, valor in correcoes.items():
        passos = [nome or int(indice) for nome, indice in _PASSO.findall(caminho)]
        no: Any = nova
        for passo in passos[:-1]:
            if isinstance(passo, int):
                no = no[passo] if isinstance(no, list) and passo < len(no) else None
            else:
                no = no.get(passo) if isinstance(no, dict) else None
            if no is None:
                break
        if isinstance(no, dict) and passos and passos[-1] in no:
            no[passos[-1]] = valor
    return nova


def iguais(a: Any, b: Any) -> bool:
    """Mesma resposta? Ignora caixa, espaço e a ordem de listas simples."""

    def simples(v: Any) -> Any:
        if v is None or v == "" or v == []:
            return None
        if isinstance(v, bool):
            return v
        if isinstance(v, list):
            return sorted(str(simples(x)) for x in v)
        if isinstance(v, (int, float)):
            return float(v)
        return re.sub(r"\s+", " ", str(v)).strip().casefold()

    return simples(a) == simples(b)


def derivar(linhas: list[dict], conhecidas: dict[str, tuple[str, Any]]) -> dict[str, tuple]:
    """Aproveita a revisão de uma extração anterior do mesmo documento.

    ``conhecidas``: caminho -> ``(avaliacao, valor certo)``. Devolve caminho ->
    ``(avaliacao, valor corrigido)`` só para o que dá para afirmar:

    - valor novo igual ao certo: correto;
    - valor novo diferente do certo, fora de lista: incorreto, com a correção;
    - dentro de lista, diferente não prova nada (o modelo pode ter devolvido as
      pessoas em outra ordem), então volta para a fila de revisão.
    """
    saida: dict[str, tuple] = {}
    for linha in linhas:
        if linha["caminho"] not in conhecidas:
            continue
        _, certo = conhecidas[linha["caminho"]]
        if iguais(linha["valor"], certo):
            saida[linha["caminho"]] = ("correto", None)
        elif "[" not in linha["caminho"]:
            saida[linha["caminho"]] = ("incorreto", certo)
    return saida
