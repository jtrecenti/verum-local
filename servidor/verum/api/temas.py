"""Temas e versões do dicionário."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from verum import armazenamento, assistente, banco, prontos
from verum.api.comum import Corpo, buscar, iso
from verum.modelos import Dicionario, Documento, Extracao, Regra, Tema
from verum.nucleo import esquema as esq

rotas = APIRouter(tags=["temas e dicionário"])


class TemaNovo(Corpo):
    nome: str = Field(min_length=1, max_length=120)
    descricao: str = ""
    modelo_pronto: str | None = Field(None, description="id de um item de /api/modelos-prontos")


class TemaMudanca(Corpo):
    nome: str | None = Field(None, min_length=1, max_length=120)
    descricao: str | None = None


class DicionarioNovo(Corpo):
    esquema: dict[str, Any] = Field(description="JSON Schema do tipo object")
    nota: str = ""
    ativar: bool = True


class Esquemas(Corpo):
    esquema: dict[str, Any]


class PedidoDeDicionario(Corpo):
    objetivo: str = Field(min_length=10, max_length=8000)
    documento_id: str | None = None


def _tema(t: Tema, s: Session) -> dict:
    ativo = dicionario_ativo(s, t.id)
    return {
        "id": t.id, "nome": t.nome, "descricao": t.descricao, "criado_em": iso(t.criado_em),
        "documentos": s.scalar(select(func.count()).select_from(Documento).where(Documento.tema_id == t.id)),
        "dicionario_ativo": {
            "id": ativo.id, "numero": ativo.numero, "variaveis": len(esq.variaveis(ativo.esquema)),
        } if ativo else None,
    }


def _versao(d: Dicionario, usos: int = 0, completo: bool = False) -> dict:
    saida = {
        "id": d.id, "tema_id": d.tema_id, "numero": d.numero, "nota": d.nota, "ativo": d.ativo,
        "criado_em": iso(d.criado_em), "variaveis": len(esq.variaveis(d.esquema)), "extracoes": usos,
    }
    return saida | {"esquema": d.esquema} if completo else saida


def dicionario_ativo(s: Session, tema_id: int) -> Dicionario | None:
    return s.scalar(select(Dicionario).where(Dicionario.tema_id == tema_id, Dicionario.ativo))


def nova_versao(s: Session, tema_id: int, esquema: dict, nota: str, ativar: bool) -> Dicionario:
    erros = esq.validar(esquema)
    if erros:
        raise HTTPException(422, "O dicionário tem problemas: " + " ".join(erros[:8]))
    ultimo = s.scalar(select(func.max(Dicionario.numero)).where(Dicionario.tema_id == tema_id)) or 0
    if ativar or not ultimo:
        s.execute(update(Dicionario).where(Dicionario.tema_id == tema_id).values(ativo=False))
    d = Dicionario(
        tema_id=tema_id, numero=ultimo + 1, esquema=esquema, nota=nota, ativo=ativar or not ultimo
    )
    s.add(d)
    s.flush()
    return d


def criar_tema(s: Session, nome: str, descricao: str = "", pronto: str | None = None) -> Tema:
    if s.scalar(select(Tema).where(func.lower(Tema.nome) == nome.lower())):
        raise HTTPException(409, f"Já existe um tema chamado {nome}.")
    t = Tema(nome=nome, descricao=descricao)
    s.add(t)
    s.flush()
    if pronto:
        modelo = prontos.PRONTOS.get(pronto)
        if not modelo:
            raise HTTPException(404, "Modelo pronto não encontrado.")
        nova_versao(s, t.id, modelo["esquema"], f"Modelo pronto: {modelo['nome']}", True)
        s.add_all(Regra(tema_id=t.id, **r) for r in modelo["regras"])
    return t


@rotas.get("/temas")
def listar_temas() -> list[dict]:
    with banco.ler() as s:
        return [_tema(t, s) for t in s.scalars(select(Tema).order_by(Tema.nome))]


@rotas.post("/temas", status_code=201)
def novo_tema(c: TemaNovo) -> dict:
    with banco.escrever() as s:
        return _tema(criar_tema(s, c.nome, c.descricao, c.modelo_pronto), s)


@rotas.patch("/temas/{id_}")
def mudar_tema(id_: int, c: TemaMudanca) -> dict:
    with banco.escrever() as s:
        t = buscar(s, Tema, id_, "Tema")
        if c.nome and s.scalar(
            select(Tema).where(func.lower(Tema.nome) == c.nome.lower(), Tema.id != id_)
        ):
            raise HTTPException(409, f"Já existe um tema chamado {c.nome}.")
        t.nome = c.nome or t.nome
        t.descricao = t.descricao if c.descricao is None else c.descricao
        s.flush()
        return _tema(t, s)


@rotas.delete("/temas/{id_}", status_code=204)
def apagar_tema(id_: int) -> None:
    """Apaga o tema e tudo dele. Os PDFs ficam 30 dias na lixeira."""
    with banco.escrever() as s:
        t = buscar(s, Tema, id_, "Tema")
        docs = [(d.id, d.nome) for d in s.scalars(select(Documento).where(Documento.tema_id == id_))]
        nome = t.nome
        s.delete(t)
    for doc_id, arquivo in docs:
        armazenamento.jogar_fora(doc_id, {"nome": arquivo, "tema": nome})


@rotas.get("/modelos-prontos")
def modelos_prontos() -> list[dict]:
    return [
        {"id": k, "nome": v["nome"], "descricao": v["descricao"], "regras": len(v["regras"]),
         "variaveis": len(esq.variaveis(v["esquema"]))}
        for k, v in prontos.PRONTOS.items()
    ]


@rotas.get("/temas/{id_}/dicionarios")
def versoes(id_: int) -> list[dict]:
    with banco.ler() as s:
        buscar(s, Tema, id_, "Tema")
        usos = dict(s.execute(select(Extracao.dicionario_id, func.count()).group_by(Extracao.dicionario_id)).all())
        q = select(Dicionario).where(Dicionario.tema_id == id_).order_by(Dicionario.numero.desc())
        return [_versao(d, usos.get(d.id, 0)) for d in s.scalars(q)]


@rotas.post("/temas/{id_}/dicionarios", status_code=201)
def criar_versao(id_: int, c: DicionarioNovo) -> dict:
    with banco.escrever() as s:
        buscar(s, Tema, id_, "Tema")
        return _versao(nova_versao(s, id_, c.esquema, c.nota, c.ativar), completo=True)


@rotas.get("/dicionarios/{id_}")
def ver_versao(id_: int) -> dict:
    with banco.ler() as s:
        return _versao(buscar(s, Dicionario, id_, "Dicionário"), completo=True)


@rotas.post("/dicionarios/{id_}/ativar")
def ativar_versao(id_: int) -> dict:
    with banco.escrever() as s:
        d = buscar(s, Dicionario, id_, "Dicionário")
        s.execute(update(Dicionario).where(Dicionario.tema_id == d.tema_id).values(ativo=False))
        d.ativo = True
        s.flush()
        return _versao(d)


@rotas.get("/dicionarios/{id_}/comparar/{outro}")
def comparar_versoes(id_: int, outro: int) -> dict:
    """O que mudou de ``id_`` para ``outro``."""
    with banco.ler() as s:
        a, b = buscar(s, Dicionario, id_, "Dicionário"), buscar(s, Dicionario, outro, "Dicionário")
        return esq.comparar(a.esquema, b.esquema)


@rotas.post("/dicionarios/validar")
def validar(c: Esquemas) -> dict:
    erros = esq.validar(c.esquema)
    return {"valido": not erros, "erros": erros,
            "variaveis": 0 if erros else len(esq.variaveis(c.esquema))}


@rotas.post("/dicionarios/gerar")
def gerar(c: PedidoDeDicionario) -> dict:
    """Propõe um dicionário a partir do objetivo da pesquisa. Não grava nada."""
    return assistente.propor_dicionario(c.objetivo, c.documento_id)
