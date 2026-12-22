"""Exportação dos dados: Excel, CSV e JSON.

As tabelas saem do dicionário:

- ``dados``: uma linha por documento, com tudo que não está dentro de lista;
- uma tabela por lista de objetos (``autores``, ``vitimas``), uma linha por item;
- ``documentos``: modelo, versão, revisão e custo de cada linha;
- ``dicionario``: o que cada coluna quer dizer, para o arquivo se explicar sozinho.

A coluna ``documento`` é o que liga uma aba à outra: dois arquivos podem ter o mesmo nome.

Campo com explicação ganha as colunas ``__pagina`` e ``__trecho``.
"""

from __future__ import annotations

import csv
import json
import zipfile
from datetime import datetime
from io import BytesIO, StringIO
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from verum.nucleo.esquema import variaveis
from verum.nucleo.revisao import SUFIXO_DA_EXPLICACAO, e_explicacao, lista_de_objetos, tipo_de

Tabela = tuple[str, list[str], list[list[Any]]]

METADADOS = [
    "arquivo", "documento", "paginas", "modelo", "versao_dicionario", "situacao_revisao",
    "variaveis_avaliadas", "variaveis_total", "texto_lido_pct", "avisos",
    "tokens_entrada", "tokens_saida", "custo_usd", "extraido_em",
]


def _celula(v: Any) -> Any:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "sim" if v else "não"
    if isinstance(v, list):
        if all(not isinstance(x, (dict, list)) for x in v):
            return "; ".join(str(x) for x in v)
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, datetime):
        return v.isoformat(timespec="seconds")
    return v


def _colunas(no: dict, prefixo: str = "") -> list[tuple[str, ...]]:
    """Caminhos dos campos de ponta do objeto, sem entrar em lista de objetos."""
    saida: list[tuple[str, ...]] = []
    base = tuple(prefixo.split(".")) if prefixo else ()
    for nome, campo in (no.get("properties") or {}).items():
        if e_explicacao(nome) or lista_de_objetos(campo):
            continue
        if tipo_de(campo) == "object" and not campo.get("enum"):
            saida += _colunas(campo, ".".join((*base, nome)))
        else:
            saida.append((*base, nome))
            if nome + SUFIXO_DA_EXPLICACAO in no["properties"]:
                for parte in ("pagina", "trecho"):
                    saida.append((*base, nome + SUFIXO_DA_EXPLICACAO, parte))
    return saida


def _titulo(caminho: tuple[str, ...]) -> str:
    if len(caminho) > 1 and e_explicacao(caminho[-2]):
        variavel = caminho[-2][: -len(SUFIXO_DA_EXPLICACAO)]
        return ".".join((*caminho[:-2], f"{variavel}__{caminho[-1]}"))
    return ".".join(caminho)


def _pegar(no: Any, caminho: tuple[str, ...]) -> Any:
    for passo in caminho:
        no = no.get(passo) if isinstance(no, dict) else None
    return no


def tabelas(esquema: dict, registros: list[dict]) -> list[Tabela]:
    """``registros``: um por documento, com ``saida`` (já corrigida) e os metadados."""
    feitas: list[Tabela] = []

    def montar(nome: str, no: dict, linhas: list[tuple[list[Any], Any]], ids: list[str]) -> None:
        colunas = _colunas(no)
        if colunas or not ids[2:]:
            feitas.append(
                (nome, [*ids, *map(_titulo, colunas)],
                 [[*i, *(_celula(_pegar(v, c)) for c in colunas)] for i, v in linhas])
            )
        descer(no, linhas, ids, ())

    def descer(no: dict, linhas: list, ids: list[str], base: tuple[str, ...]) -> None:
        for campo_nome, campo in (no.get("properties") or {}).items():
            caminho = (*base, campo_nome)
            if lista_de_objetos(campo):
                filhas = [
                    ([*i, n + 1], item)
                    for i, v in linhas
                    for n, item in enumerate(_pegar(v, caminho) or [])
                ]
                montar(campo_nome, campo["items"], filhas, [*ids, f"n_{campo_nome}"])
            elif isinstance(campo, dict) and tipo_de(campo) == "object" and not campo.get("enum"):
                descer(campo, linhas, ids, caminho)

    montar("dados", esquema, [([r["arquivo"], r["documento"]], r.get("saida") or {}) for r in registros],
           ["arquivo", "documento"])
    feitas.append(
        ("documentos", METADADOS, [[_celula(r.get(c)) for c in METADADOS] for r in registros])
    )
    feitas.append(
        ("dicionario", ["variavel", "tipo", "categorias", "instrucao"],
         [[chave, "categoria" if c.get("enum") else tipo_de(c),
           "; ".join(str(o) for o in (c.get("enum") or (c.get("items") or {}).get("enum") or []) if o),
           str(c.get("description") or "")]
          for chave, c in variaveis(esquema).items()])
    )
    return feitas


def _nome_da_aba(nome: str, usados: set[str]) -> str:
    limpo = "".join("_" if c in r"[]:*?/\\" else c for c in nome)[:31] or "aba"
    final, n = limpo, 2
    while final.casefold() in usados:
        final = f"{limpo[:28]}_{n}"
        n += 1
    usados.add(final.casefold())
    return final


def para_excel(esquema: dict, registros: list[dict]) -> bytes:
    livro = Workbook()
    livro.remove(livro.active)
    usados: set[str] = set()
    for nome, colunas, linhas in tabelas(esquema, registros):
        aba = livro.create_sheet(_nome_da_aba(nome, usados))
        aba.append(colunas)
        for celula in aba[1]:
            celula.font = Font(bold=True, color="FFFFFF")
            celula.fill = PatternFill("solid", fgColor="0E2B47")
            celula.alignment = Alignment(vertical="center")
        for linha in linhas:
            # caractere de controle vindo de OCR derruba o openpyxl
            aba.append([
                ILLEGAL_CHARACTERS_RE.sub("", v)[:32_767] if isinstance(v, str) else v
                for v in linha
            ])
            for celula in aba[aba.max_row]:
                # texto que começa com "=" veio de um documento, não é fórmula nossa:
                # sem isto, abrir a planilha executaria o que um PDF mandasse
                if celula.data_type == "f":
                    celula.data_type = "s"
        aba.freeze_panes = "B2"
        if linhas:
            aba.auto_filter.ref = aba.dimensions
        for i, coluna in enumerate(colunas, 1):
            maior = max([len(str(coluna)), *(len(str(x[i - 1])) for x in linhas[:50])])
            aba.column_dimensions[get_column_letter(i)].width = min(max(maior + 2, 10), 60)
    buf = BytesIO()
    livro.save(buf)
    return buf.getvalue()


def para_csv(esquema: dict, registros: list[dict]) -> bytes:
    """Um .zip com um CSV por tabela (UTF-8 com BOM, para o Excel abrir certo)."""
    buf = BytesIO()
    usados: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, colunas, linhas in tabelas(esquema, registros):
            texto = StringIO()
            escritor = csv.writer(texto)
            escritor.writerow(colunas)
            for linha in linhas:
                # aspas simples na frente: o Excel também executa fórmula vinda de CSV
                escritor.writerow([
                    f"'{v}" if isinstance(v, str) and v[:1] in "=+@\t\r" and v else v for v in linha
                ])
            z.writestr(f"{_nome_da_aba(nome, usados)}.csv", "﻿" + texto.getvalue())
    return buf.getvalue()


def para_json(esquema: dict, registros: list[dict]) -> bytes:
    return json.dumps(
        {"dicionario": esquema, "documentos": registros}, ensure_ascii=False, indent=2, default=str
    ).encode()
