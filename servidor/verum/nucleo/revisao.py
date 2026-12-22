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


def _item(caminho: str) -> str:
    """``vitimas[1].idade`` -> ``vitimas[1]``; vazio para o que não está em lista."""
    m = re.match(r"[^\[]*\[\d+\]", caminho)
    return m[0] if m else ""


def derivar(
    novas: list[dict], antigas: list[dict], avaliacoes: dict[str, tuple[str, bool, Any]],
    comparaveis: set[str],
) -> dict[str, tuple[str, Any]]:
    """Aproveita a revisão da extração anterior do mesmo documento.

    ``novas`` e ``antigas``: linhas de ``achatar``. ``avaliacoes``: caminho ->
    ``(resultado, tem_correcao, valor_corrigido)``. ``comparaveis``: chaves que
    perguntam a mesma coisa nas duas versões do dicionário. Devolve caminho ->
    ``(resultado, valor corrigido)`` só para o que dá para afirmar:

    - fora de lista: igual ao certo, correto; diferente, incorreto com a correção (ou
      parcial, se é o mesmo valor que a pessoa já tinha achado parcial);
    - dentro de lista: só quando o item inteiro bate com um item antigo já corrigido.
      A posição não quer dizer nada, porque o modelo pode ter trocado a ordem das
      pessoas: "Condenado" no lugar de "Condenado" pode ser o réu errado.
    """
    certos: dict[str, Any] = {}  # o que a pessoa disse ser a resposta
    for x in antigas:
        resultado, tem, corrigido = avaliacoes.get(x["caminho"], ("", False, None))
        if tem:
            certos[x["caminho"]] = corrigido
        elif resultado == "correto":
            certos[x["caminho"]] = x["valor"]

    saida: dict[str, tuple[str, Any]] = {}
    soltas = {x["caminho"]: x for x in antigas if not _item(x["caminho"])}
    itens_novos: dict[str, dict[str, dict]] = {}
    for x in novas:
        c = x["caminho"]
        if item := _item(c):
            itens_novos.setdefault(item, {})[c[len(item):]] = x
        elif c in certos and c in soltas and x["chave"] in comparaveis:
            if iguais(x["valor"], certos[c]):
                saida[c] = ("correto", None)
            elif avaliacoes[c][0] == "parcial" and iguais(x["valor"], soltas[c]["valor"]):
                saida[c] = ("parcial", certos[c])
            else:
                saida[c] = ("incorreto", certos[c])

    itens_antigos: dict[str, dict[str, dict]] = {}
    for x in antigas:
        if item := _item(x["caminho"]):
            itens_antigos.setdefault(item, {})[x["caminho"][len(item):]] = x
    livres = list(itens_antigos)
    for item, campos in itens_novos.items():
        if any(x["chave"] not in comparaveis for x in campos.values()):
            continue
        for antigo in livres:
            dele = itens_antigos[antigo]
            if antigo.split("[")[0] == item.split("[")[0] and dele.keys() == campos.keys() and all(
                iguais(x["valor"], certos.get(antigo + resto, dele[resto]["valor"]))
                for resto, x in campos.items()
            ):
                livres.remove(antigo)
                saida |= {item + r: ("correto", None) for r in campos if antigo + r in certos}
                break
    return saida
