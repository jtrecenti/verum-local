"""O que todos os provedores têm em comum: pedido, resposta e erros em português."""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from verum import chaves
from verum import texto as leitor

TEMPO_LIMITE = 900.0
"""Segundos. Documento de centenas de páginas com raciocínio passa dos 10 minutos."""

PDF_MAXIMO = 45_000_000
"""O menor dos limites oficiais é 50 MB por arquivo."""
USE_O_OCR = "Para este documento, use a leitura por texto, em Configurações."

Tipo = Literal[
    "chave",  # chave errada ou sem permissão: para o lote, não adianta insistir
    "credito",  # sem saldo: idem
    "limite",  # requisições demais: espera e tenta de novo
    "temporario",  # fora do ar ou rede: idem
    "complexidade",  # o provedor recusou o esquema: tenta de outro jeito
    "grande",  # o texto não coube na janela
    "recusa",  # o modelo se negou a responder
    "resposta",  # respondeu algo que não dá para usar: tenta de novo
    "modelo",  # modelo não existe para esta chave: para o lote
    "configuracao",
]
PARA_O_LOTE = {"chave", "credito", "modelo", "configuracao"}
TENTA_DE_NOVO = {"limite", "temporario", "resposta"}


class ErroDoProvedor(Exception):
    tokens = (0, 0)
    """Entrada e saída cobradas mesmo sem resposta que preste."""

    def __init__(self, tipo: Tipo, mensagem: str, espera: float | None = None) -> None:
        self.tipo = tipo
        self.mensagem = chaves.esconder(mensagem)
        self.espera = espera
        super().__init__(self.mensagem)


@dataclass(frozen=True)
class Pedido:
    modelo: str
    sistema: str
    mensagem: str
    esquema: dict[str, Any]
    """O dicionário da pessoa. Cada adaptador o traduz para o que seu provedor aceita."""
    esforco: str = "low"
    livre: bool = False
    """Sem saída estruturada: o esquema vai escrito na instrução."""
    arquivo: Path | None = None
    """O PDF original, para o modelo ler no lugar do texto."""


@dataclass(frozen=True)
class Resposta:
    dados: Any
    tokens_entrada: int = 0
    tokens_saida: int = 0
    avisos: list[str] = field(default_factory=list)


def pdf_em_base64(arquivo: Path, *, paginas_maximas: int | None = None) -> str:
    """O arquivo pronto para o envio, ou o motivo de ele não caber, antes de gastar."""
    tamanho = arquivo.stat().st_size
    if tamanho > PDF_MAXIMO:
        raise ErroDoProvedor("grande", f"O PDF tem {tamanho / 1e6:.0f} MB, e o provedor aceita até "
                                       f"{PDF_MAXIMO / 1e6:.0f} MB. {USE_O_OCR}")
    conferir_paginas(arquivo, paginas_maximas)
    return base64.b64encode(arquivo.read_bytes()).decode()


def conferir_paginas(arquivo: Path, maximo: int | None) -> int:
    n = leitor.contar_paginas(arquivo)
    if maximo and n > maximo:
        raise ErroDoProvedor("grande", f"O PDF tem {n} páginas, e dá para enviar até {maximo}. {USE_O_OCR}")
    return n


@contextmanager
def cobrados(entrada: int | None, saida: int | None) -> Iterator[None]:
    """Daqui em diante a chamada já foi paga: o erro leva junto quanto custou."""
    try:
        yield
    except ErroDoProvedor as e:
        e.tokens = (entrada or 0, saida or 0)
        raise


def ler_json(texto: str) -> Any:
    """O JSON da resposta, mesmo cercado de ``` ou de conversa."""
    texto = (texto or "").strip()
    try:
        return json.loads(texto)
    except ValueError:
        pass
    inicio = texto.find("{")
    if inicio >= 0:
        try:
            return json.JSONDecoder().raw_decode(texto[inicio:])[0]
        except ValueError:
            pass
    raise ErroDoProvedor("resposta", "O modelo não devolveu um JSON válido.")


def _espera(e: Any) -> float | None:
    cabecalhos = getattr(getattr(e, "response", None), "headers", None) or {}
    try:
        return min(float(cabecalhos.get("retry-after")), 3600)
    except (TypeError, ValueError):
        return None


_COMPLEXO = re.compile(
    r"too complex|grammar is too large|too many (states|schema|properties|optional|parameters)|constraint is too|"
    r"schema.{0,40}(not supported|unsupported|invalid|exceed|too)|invalid.{0,20}schema|"
    r"response_format|json_schema|output_config\.format|union type",
    re.I | re.S,
)
_GRANDE = re.compile(
    r"context.{0,10}(length|window)|too long|maximum.{0,30}tokens|exceeds the maximum number of tokens|"
    r"input token count|too large",
    re.I,
)
_CREDITO = re.compile(r"insufficient_quota|credit balance|billing|exceeded your current quota.{0,40}plan", re.I)


def traduzir(e: Exception, nome: str) -> ErroDoProvedor:
    codigo = getattr(e, "status_code", None) or getattr(e, "code", None)
    texto = str(e)
    # esconder antes de cortar: um pedaço de chave não seria reconhecido depois
    curto = chaves.esconder(re.sub(r"\s+", " ", texto))[:300]
    tipo_do_erro = type(e).__name__.lower()
    if not isinstance(codigo, int):
        if "timeout" in tipo_do_erro or "timed out" in texto.lower():
            return ErroDoProvedor("temporario", f"{nome} demorou demais para responder.")
        if "connect" in tipo_do_erro or "network" in tipo_do_erro or "protocol" in tipo_do_erro:
            return ErroDoProvedor(
                "temporario", f"Não consegui falar com {nome}. Confira a internet ou o endereço."
            )
        return ErroDoProvedor("temporario", f"{nome}: {curto}")
    if codigo in (400, 413, 422, 429, 402, 403) and _CREDITO.search(texto) and "per minute" not in texto:
        return ErroDoProvedor(
            "credito", f"A conta em {nome} está sem saldo ou sem forma de pagamento. {curto}"
        )
    if codigo == 401 or (codigo == 400 and re.search(r"api key not valid|api_key_invalid", texto, re.I)):
        return ErroDoProvedor("chave", f"{nome} recusou a chave de API. Confira em Configurações.")
    if codigo == 403:
        return ErroDoProvedor("chave", f"A chave não tem permissão para isto em {nome}. {curto}")
    if codigo == 404:
        return ErroDoProvedor("modelo", f"{nome} não encontrou este modelo para a sua chave. {curto}")
    if codigo == 429:
        return ErroDoProvedor("limite", f"{nome} pediu para ir mais devagar.", _espera(e))
    if codigo >= 500 or codigo in (408, 409):
        return ErroDoProvedor("temporario", f"{nome} está instável no momento (erro {codigo}).", _espera(e))
    if _COMPLEXO.search(texto):
        return ErroDoProvedor("complexidade", f"{nome} recusou o dicionário. {curto}")
    if codigo == 413 or _GRANDE.search(texto):
        return ErroDoProvedor("grande", f"O documento não coube na janela do modelo. {curto}")
    return ErroDoProvedor("configuracao", f"{nome} recusou o pedido: {curto}")
