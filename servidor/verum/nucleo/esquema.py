"""O dicionário (JSON Schema) e o caminho dele até o modelo e de volta.

O dicionário guardado é um JSON Schema comum, com os tipos ``string``, ``number``,
``integer``, ``boolean``, ``enum``, ``array`` e ``object``. A ``description`` de
cada campo é a instrução que o modelo recebe.

Nenhum provedor aceita JSON Schema inteiro, e cada um recusa uma parte diferente.
Por isso o dicionário nunca vai cru: ``para_transporte`` gera a versão que o
provedor entende e ``normalizar`` traz a resposta de volta para os tipos do
dicionário, tolerando o que dá para tolerar e avisando o que não dá.
"""

from __future__ import annotations

import json
import re
from typing import Any

from verum.nucleo.numeros import ler_numero
from verum.nucleo.revisao import (
    SUFIXO_DA_EXPLICACAO,
    e_explicacao,
    lista_de_objetos,
    tipo_de,
)

PRIMITIVOS = {"string", "number", "integer", "boolean"}
TIPOS = PRIMITIVOS | {"array", "object"}
NOME_VALIDO = re.compile(r"^[a-z][a-z0-9_]*$")
PROFUNDIDADE_MAXIMA = 6

# O Gemini recusa esquemas grandes ("Constraint is too tall"). A plataforma
# original mediu o teto na prática; 20 mil caracteres deixam folga. Acima disso o
# dicionário é repartido pelos blocos de topo, e o documento é lido mais vezes.
LIMITE_POR_LEITURA = {"gemini": 20_000}


class EsquemaInvalido(ValueError):
    """Dicionário que não dá para usar. ``erros`` traz uma frase por problema."""

    def __init__(self, erros: list[str]) -> None:
        self.erros = erros
        super().__init__("; ".join(erros))


def validar(esquema: Any) -> list[str]:
    """Problemas do dicionário, em português. Lista vazia quando está tudo certo."""
    if not isinstance(esquema, dict):
        return ["O dicionário precisa ser um objeto JSON."]
    erros: list[str] = []

    def conferir(no: dict, caminho: str, nivel: int) -> None:
        props = no.get("properties")
        if not isinstance(props, dict) or not props:
            erros.append(f"{caminho or 'O dicionário'}: não tem nenhum campo.")
            return
        if nivel > PROFUNDIDADE_MAXIMA:
            erros.append(f"{caminho}: passou de {PROFUNDIDADE_MAXIMA} níveis de aninhamento.")
            return
        for nome, campo in props.items():
            onde = f"{caminho}.{nome}" if caminho else nome
            if not NOME_VALIDO.match(nome):
                erros.append(f"{onde}: nome inválido (use a-z, 0-9 e _, começando por letra).")
            if e_explicacao(nome) and nome[: -len(SUFIXO_DA_EXPLICACAO)] not in props:
                erros.append(f"{onde}: o sufixo {SUFIXO_DA_EXPLICACAO} é reservado.")
            if not isinstance(campo, dict):
                erros.append(f"{onde}: definição inválida.")
                continue
            tipo = tipo_de(campo)
            if "enum" in campo:
                opcoes = campo["enum"]
                if not isinstance(opcoes, list) or not [o for o in opcoes if o not in (None, "")]:
                    erros.append(f"{onde}: campo categórico sem nenhuma categoria.")
            elif tipo not in TIPOS:
                erros.append(f"{onde}: tipo '{tipo}' não existe aqui.")
            elif tipo == "object":
                conferir(campo, onde, nivel + 1)
            elif tipo == "array":
                itens = campo.get("items")
                if isinstance(itens, dict) and tipo_de(itens) == "object":
                    conferir(itens, f"{onde}[]", nivel + 1)

    conferir(esquema, "", 1)
    return erros


def exigir_valido(esquema: Any) -> dict:
    erros = validar(esquema)
    if erros:
        raise EsquemaInvalido(erros)
    return esquema


# --------------------------------------------------------------------------- #
# Ida: do dicionário para o provedor
# --------------------------------------------------------------------------- #
def para_transporte(esquema: dict, *, nulos: bool = True) -> dict:
    """O dicionário no formato que a saída estruturada dos provedores aceita.

    Todo campo é obrigatório e aceita "não encontrei". É de propósito: campo
    opcional o modelo pula em silêncio, e campo obrigatório sem saída ele inventa.

    ``nulos=False`` troca o ``null`` por texto vazio. A Anthropic limita a 16 os
    campos com união de tipos, número que qualquer dicionário de verdade passa;
    sem união, número vai como texto e ``normalizar`` converte na volta.
    """

    def folha(campo: dict) -> dict:
        desc = str(campo.get("description") or "").strip()
        extra = {"description": desc} if desc else {}
        if campo.get("enum"):
            opcoes = [str(o) for o in campo["enum"] if o not in (None, "")]
            if nulos:
                return {"anyOf": [{"type": "string", "enum": opcoes}, {"type": "null"}], **extra}
            return {"type": "string", "enum": [*opcoes, ""], **extra}
        tipo = tipo_de(campo)
        if tipo not in PRIMITIVOS:
            tipo = "string"
        if nulos:
            return {"anyOf": [{"type": tipo}, {"type": "null"}], **extra}
        if tipo in ("number", "integer"):
            extra["description"] = f"{desc} (só um número, em algarismos, sem separador de milhar)".strip()
        if tipo == "boolean":
            return {"type": "string", "enum": ["true", "false", ""], **extra}
        return {"type": "string", **extra}

    def no(campo: dict) -> dict:
        desc = str(campo.get("description") or "").strip()
        extra = {"description": desc} if desc else {}
        if campo.get("enum"):
            return folha(campo)
        tipo = tipo_de(campo)
        if tipo == "object":
            return {**objeto(campo), **extra}
        if tipo == "array":
            itens = campo.get("items") or {"type": "string"}
            if tipo_de(itens) == "object":
                return {"type": "array", "items": objeto(itens), **extra}
            if itens.get("enum"):
                opcoes = [str(o) for o in itens["enum"] if o not in (None, "")]
                return {"type": "array", "items": {"type": "string", "enum": opcoes}, **extra}
            t = tipo_de(itens)
            return {"type": "array", "items": {"type": t if t in PRIMITIVOS else "string"}, **extra}
        return folha(campo)

    def objeto(campo: dict) -> dict:
        props = {n: no(c) for n, c in (campo.get("properties") or {}).items()}
        return {
            "type": "object",
            "properties": props,
            "required": list(props),
            "additionalProperties": False,
        }

    return objeto(esquema)


def tamanho(esquema: Any) -> int:
    return len(json.dumps(esquema, ensure_ascii=False))


def repartir(esquema: dict, limite: int | None) -> list[dict]:
    """Divide o dicionário em leituras que cabem no limite do provedor.

    O corte é pelos blocos de topo, do maior para o menor. Bloco que sozinho passa
    do limite vira uma leitura só dele: quebrar dentro mudaria a estrutura que a
    pessoa desenhou.
    """
    props = esquema.get("properties") or {}
    if limite is None or len(props) <= 1 or tamanho(para_transporte(esquema)) <= limite:
        return [esquema]
    pesos = {
        nome: tamanho(para_transporte({"type": "object", "properties": {nome: c}}))
        for nome, c in props.items()
    }
    partes: list[list[str]] = []
    ocupado: list[int] = []
    for nome in sorted(pesos, key=pesos.__getitem__, reverse=True):
        for i, usado in enumerate(ocupado):
            if usado + pesos[nome] <= limite:
                partes[i].append(nome)
                ocupado[i] += pesos[nome]
                break
        else:
            partes.append([nome])
            ocupado.append(pesos[nome])
    return [
        {**{k: v for k, v in esquema.items() if k != "required"},
         "properties": {n: props[n] for n in props if n in nomes}}
        for nomes in partes
    ]


def leituras_por_documento(esquema: dict, provedor: str) -> int:
    return len(repartir(esquema, LIMITE_POR_LEITURA.get(provedor)))


# --------------------------------------------------------------------------- #
# Volta: da resposta do modelo para os tipos do dicionário
# --------------------------------------------------------------------------- #
_VERDADEIROS = {"true", "sim", "verdadeiro", "1", "yes"}
_FALSOS = {"false", "não", "nao", "falso", "0", "no"}


def _so_texto_valido(v: Any) -> Any:
    """Emoji cortado ao meio passa pelo JSON, mas nenhum arquivo aceita gravá-lo."""
    if isinstance(v, str):
        return v.encode("utf-8", "ignore").decode()
    if isinstance(v, list):
        return [_so_texto_valido(x) for x in v]
    if isinstance(v, dict):
        return {_so_texto_valido(k): _so_texto_valido(x) for k, x in v.items()}
    return v


def normalizar(esquema: dict, resposta: Any) -> tuple[dict, list[str]]:
    """Encaixa a resposta no dicionário. Devolve ``(saida, avisos)``.

    Um valor fora do tipo não derruba a extração inteira: ele vira vazio e gera um
    aviso com o nome do campo. Perder 100 variáveis porque uma veio torta seria
    pior do que marcar a torta.
    """
    avisos: list[str] = []

    def valor(campo: dict, v: Any, onde: str) -> Any:
        if campo.get("enum"):
            if v in (None, ""):
                return None
            opcoes = {str(o).casefold().strip(): o for o in campo["enum"] if o not in (None, "")}
            achado = opcoes.get(str(v).casefold().strip())
            if achado is None:
                avisos.append(f"{onde}: o modelo respondeu '{v}', que não está nas categorias.")
            return achado
        tipo = tipo_de(campo)
        if tipo == "object":
            if v is not None and not isinstance(v, dict):
                avisos.append(f"{onde}: esperava um bloco e veio outra coisa.")
            return objeto(campo, v if isinstance(v, dict) else {}, onde)
        if tipo == "array":
            if v in (None, ""):
                return []
            if not isinstance(v, list):
                avisos.append(f"{onde}: esperava uma lista e veio um valor só.")
                v = [v]
            itens = campo.get("items") or {"type": "string"}
            saida = [valor(itens, item, f"{onde}[{i}]") for i, item in enumerate(v)]
            return [s for s in saida if s is not None]
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        if tipo in ("number", "integer"):
            n = ler_numero(v)
            if n is None or (tipo == "integer" and not isinstance(n, int)):
                oque = "número inteiro" if tipo == "integer" else "número"
                avisos.append(f"{onde}: esperava um {oque} e veio '{v}'.")
                return None
            return n
        if tipo == "boolean":
            if isinstance(v, bool):
                return v
            t = str(v).strip().casefold()
            if t in _VERDADEIROS | _FALSOS:
                return t in _VERDADEIROS
            avisos.append(f"{onde}: esperava sim ou não e veio '{v}'.")
            return None
        return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)

    def objeto(campo: dict, v: dict, onde: str) -> dict:
        saida: dict[str, Any] = {}
        for nome, c in (campo.get("properties") or {}).items():
            x = valor(c, v.get(nome), f"{onde}.{nome}" if onde else nome)
            # explicação sem trecho não explica nada: some em vez de virar bloco vazio
            if e_explicacao(nome) and not (isinstance(x, dict) and x.get("trecho")):
                continue
            saida[nome] = x
        return saida

    resposta = _so_texto_valido(resposta)
    if not isinstance(resposta, dict):
        return objeto(esquema, {}, ""), ["O modelo não devolveu um objeto JSON."]
    return objeto(esquema, resposta, ""), avisos


# --------------------------------------------------------------------------- #
# Comparar duas versões do dicionário
# --------------------------------------------------------------------------- #
def variaveis(esquema: dict) -> dict[str, dict]:
    """Todas as variáveis de ponta, pela chave (``dados.data_fato``, ``autores[].nome``)."""
    saida: dict[str, dict] = {}

    def andar(no: dict, prefixo: str) -> None:
        for nome, campo in (no.get("properties") or {}).items():
            if e_explicacao(nome) or not isinstance(campo, dict):
                continue
            if tipo_de(campo) == "object" and not campo.get("enum"):
                andar(campo, f"{prefixo}{nome}.")
            elif lista_de_objetos(campo):
                andar(campo["items"], f"{prefixo}{nome}[].")
            else:
                saida[f"{prefixo}{nome}"] = campo

    andar(esquema or {}, "")
    return saida


def categorias(campo: dict) -> list:
    """As opções do campo, seja de escolha única ou múltipla."""
    itens = campo.get("items")
    return campo.get("enum") or (itens.get("enum") if isinstance(itens, dict) else None) or []


def mesma_pergunta(antes: dict, depois: dict) -> set[str]:
    """Chaves das variáveis que perguntam a mesma coisa nas duas versões."""
    def pergunta(c: dict) -> tuple:
        itens = c.get("items")
        return (tipo_de(c), tipo_de(itens) if isinstance(itens, dict) else "",
                [str(o) for o in categorias(c)], str(c.get("description") or "").strip())

    a, d = variaveis(antes), variaveis(depois)
    return {k for k in a.keys() & d.keys() if pergunta(a[k]) == pergunta(d[k])}


def comparar(antes: dict, depois: dict) -> dict[str, list]:
    """O que mudou entre duas versões, variável por variável."""
    a, d = variaveis(antes), variaveis(depois)
    alteradas = []
    for nome in a.keys() & d.keys():
        mudou = [
            {"o_que": rotulo, "antes": x, "depois": y}
            for rotulo, x, y in (
                ("tipo", tipo_de(a[nome]), tipo_de(d[nome])),
                ("instrução", a[nome].get("description") or "", d[nome].get("description") or ""),
                ("categorias", categorias(a[nome]), categorias(d[nome])),
            )
            if x != y
        ]
        if mudou:
            alteradas.append({"variavel": nome, "mudancas": mudou})
    return {
        "incluidas": sorted(d.keys() - a.keys()),
        "removidas": sorted(a.keys() - d.keys()),
        "alteradas": sorted(alteradas, key=lambda x: x["variavel"]),
    }
