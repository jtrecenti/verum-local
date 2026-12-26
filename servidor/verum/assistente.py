"""IA para montar o dicionário e escrever regras. Só propõe: quem grava é a pessoa."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

from fastapi import HTTPException

from verum import armazenamento, banco, catalogo, gastos, precos, preferencias, provedores, regras
from verum.nucleo import esquema, instrucoes
from verum.provedores import ErroDoProvedor, Pedido

_CAMPO = {
    "nome": {"type": "string", "description": "snake_case, sem acento"},
    "instrucao": {"type": "string", "description": "como preencher o campo"},
    "tipo": {"type": "string", "enum": ["texto", "numero", "sim_nao", "categoria"]},
    "categorias": {"type": "array", "items": {"type": "string"},
                   "description": "só quando o tipo é categoria; senão, lista vazia"},
}
ESQUEMA_DA_PROPOSTA = {
    "type": "object",
    "properties": {
        "blocos": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nome": {"type": "string", "description": "snake_case, sem acento"},
                    "instrucao": {"type": "string"},
                    "repete": {"type": "boolean", "description": "true quando é uma lista, como pessoas"},
                    "campos": {"type": "array", "items": {"type": "object", "properties": _CAMPO}},
                },
            },
        }
    },
}
ESQUEMA_DA_REGRA = {
    "type": "object",
    "properties": {
        "nome": {"type": "string", "description": "título curto da regra"},
        "explicacao": {"type": "string", "description": "o que a regra confere, em uma frase"},
        "codigo": {"type": "string", "description": "a função verificar(doc)"},
    },
}


def _chamar(sistema: str, mensagem: str, formato: dict, uso: str) -> dict:
    with banco.ler() as s:
        p = preferencias.todas(s)
    if not catalogo.modelo(p["provedor"], p["modelo"]):
        precos.garantir(p["provedor"], p["modelo"])
    with banco.ler() as s:
        teto = gastos.teto_atingido(s, p["provedor"], p["modelo"])
    if not p["provedor"] or p["provedor"] == "demo":
        raise HTTPException(
            409, "Isto precisa de um modelo de IA de verdade. Configure uma chave e escolha o modelo "
                 "padrão em Configurações.",
        )
    if teto:
        raise HTTPException(409, teto)
    try:
        r = provedores.chamar(
            p["provedor"],
            Pedido(modelo=p["modelo"], sistema=sistema, mensagem=mensagem, esquema=formato,
                   esforco=p["esforco"]),
        )
    except ErroDoProvedor as e:
        gastos.registrar(p["provedor"], p["modelo"], uso, *e.tokens)
        raise HTTPException(502, e.mensagem) from e
    gastos.registrar(p["provedor"], p["modelo"], uso, r.tokens_entrada, r.tokens_saida)
    return esquema.normalizar(formato, r.dados)[0]


def nome_de_campo(bruto: Any, usados: set[str]) -> str:
    s = unicodedata.normalize("NFD", str(bruto or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", s)).strip("_") or "campo"
    s = s if s[0].isalpha() else f"campo_{s}"
    final, n = s, 2
    while final in usados:
        final, n = f"{s}_{n}", n + 1
    usados.add(final)
    return final


def propor_dicionario(objetivo: str, documento_id: str | None) -> dict:
    mensagem = f"Objetivo da pesquisa:\n{objetivo}"
    if documento_id:
        try:
            amostra = armazenamento.ler_texto(documento_id)[:60_000]
        except ValueError as e:
            raise HTTPException(404, "Documento não encontrado.") from e
        if sum(c.isalnum() for c in amostra) < 200:
            raise HTTPException(409, "Este documento ainda não tem texto para servir de exemplo. Na revisão ou na "
                                     "tela Documentos, escolha outro, ou ligue o OCR em Configurações.")
        mensagem += f"\n\nExemplo de documento:\n<documento>\n{amostra}\n</documento>"
    r = _chamar(instrucoes.SISTEMA_DICIONARIO, mensagem, ESQUEMA_DA_PROPOSTA, "dicionario")
    props: dict[str, Any] = {}
    nomes: set[str] = set()
    for bloco in r.get("blocos") or []:
        campos: dict[str, Any] = {}
        usados: set[str] = set()
        for c in bloco.get("campos") or []:
            campo: dict[str, Any] = {"type": "string", "description": c.get("instrucao") or ""}
            categorias = list(dict.fromkeys(x for x in c.get("categorias") or [] if x))
            if c.get("tipo") == "categoria" and categorias:
                campo["enum"] = categorias
            elif c.get("tipo") in ("numero", "sim_nao"):
                campo["type"] = "number" if c["tipo"] == "numero" else "boolean"
            campos[nome_de_campo(c.get("nome"), usados)] = campo
        if not campos:
            continue
        objeto = {"type": "object", "properties": campos}
        descricao = bloco.get("instrucao") or ""
        props[nome_de_campo(bloco.get("nome"), nomes)] = (
            {"type": "array", "description": descricao, "items": objeto}
            if bloco.get("repete") else {**objeto, "description": descricao}
        )
    if not props:
        raise HTTPException(502, "O modelo não propôs nenhum campo. Descreva melhor o objetivo.")
    return {"esquema": {"type": "object", "properties": props}}


def propor_regra(pedido: str, dicionario: dict) -> dict:
    campos = {
        chave: {k: v for k, v in (("tipo", esquema.tipo_de(c)), ("categorias", c.get("enum")),
                                  ("instrucao", c.get("description"))) if v}
        for chave, c in esquema.variaveis(dicionario).items()
    }
    base = (
        "Campos do dicionário ([] indica lista):\n"
        f"{json.dumps(campos, ensure_ascii=False, indent=1)}\n\nRegra pedida:\n{pedido}"
    )
    mensagem = base
    for tentativa in range(2):
        r = _chamar(instrucoes.SISTEMA_REGRA, mensagem, ESQUEMA_DA_REGRA, "regra")
        codigo = re.sub(r"^```\w*\n|\n?```$", "", (r.get("codigo") or "").strip())
        try:
            regras.conferir_codigo(codigo)
            return {"nome": r.get("nome") or pedido[:80], "descricao": r.get("explicacao") or pedido,
                    "codigo": codigo}
        except regras.RegraRecusada as e:
            if tentativa:
                raise HTTPException(502, f"O modelo escreveu uma regra que não pode rodar aqui: {e}") from e
            mensagem = f"{base}\n\nSua tentativa anterior foi recusada: {e}\nTentativa:\n{codigo}"
    raise AssertionError
