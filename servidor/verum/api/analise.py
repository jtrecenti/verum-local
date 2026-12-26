"""Painel, regras de conferência e exportação."""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from verum import assistente, banco, gastos, regras
from verum.api.comum import Corpo, buscar, iso
from verum.api.documentos import situacoes
from verum.api.temas import dicionario_ativo
from verum.modelos import Avaliacao, Dicionario, Documento, Extracao, Regra, Tema
from verum.nucleo import planilha
from verum.nucleo.revisao import achatar, aplicar_correcoes

rotas = APIRouter(tags=["análise"])
_PIOR = {"incorreto": 4, "parcial": 3, "correto": 2, "sem_avaliacao": 1, "vazio": 0}


def ultimas(s: Session, tema_id: int, dicionario_id: int | None = None) -> list[Extracao]:
    """A extração mais recente de cada documento do tema."""
    q = select(func.max(Extracao.id)).join(Documento).where(Documento.tema_id == tema_id)
    if dicionario_id:
        q = q.where(Extracao.dicionario_id == dicionario_id)
    return list(
        s.scalars(
            select(Extracao).where(Extracao.id.in_(q.group_by(Extracao.documento_id)))
            .options(selectinload(Extracao.avaliacoes), joinedload(Extracao.documento),
                     joinedload(Extracao.dicionario))
            .join(Documento).order_by(Documento.nome)
        )
    )


def corrigida(e: Extracao) -> dict:
    return aplicar_correcoes(e.saida, {a.caminho: a.valor_corrigido for a in e.avaliacoes if a.tem_correcao})


@rotas.get("/temas/{id_}/painel")
def painel(id_: int, dicionario_id: int | None = None) -> dict:
    with banco.ler() as s:
        buscar(s, Tema, id_, "Tema")
        docs = list(s.scalars(select(Documento).where(Documento.tema_id == id_)))
        contagem: dict[str, int] = defaultdict(int)
        for x in situacoes(s, docs).values():
            contagem[x["situacao"]] += 1

        extracoes = ultimas(s, id_, dicionario_id)
        por_variavel: dict[str, dict[str, int]] = {}
        mapa = []
        for e in extracoes:
            julgadas = {a.caminho: a.resultado for a in e.avaliacoes}
            celulas: dict[str, str] = {}
            for x in achatar(e.dicionario.esquema, e.saida):
                v = por_variavel.setdefault(
                    x["chave"], {"titulo": x["titulo"], "total": 0, "preenchidas": 0, "correto": 0, "parcial": 0, "incorreto": 0}
                )
                v["total"] += 1
                cheia = x["valor"] not in (None, "", [])
                v["preenchidas"] += cheia
                estado = julgadas.get(x["caminho"]) or ("sem_avaliacao" if cheia else "vazio")
                if estado in v:
                    v[estado] += 1
                # várias vítimas, uma célula: mostra o pior caso
                if _PIOR[estado] >= _PIOR.get(celulas.get(x["chave"], "vazio"), 0):
                    celulas[x["chave"]] = estado
            mapa.append({"documento_id": e.documento_id, "nome": e.documento.nome, "celulas": celulas})

        # todas as extrações, não só a última: é a comparação entre versões e modelos
        comparacao = [
            {"dicionario_id": d, "versao": n, "modelo": m, "enviado": env, "documentos": docs_, "avaliadas": total,
             "corretas": certas or 0}
            for d, n, m, env, docs_, total, certas in s.execute(
                select(Dicionario.id, Dicionario.numero, Extracao.modelo, Extracao.enviado,
                       func.count(Extracao.documento_id.distinct()), func.count(Avaliacao.caminho),
                       func.sum(Avaliacao.resultado == "correto"))
                .select_from(Extracao).join(Dicionario)
                .join(Avaliacao, Avaliacao.extracao_id == Extracao.id)
                .where(Dicionario.tema_id == id_)
                .group_by(Dicionario.id, Dicionario.numero, Extracao.modelo, Extracao.enviado)
                .order_by(Dicionario.numero.desc(), Extracao.modelo, Extracao.enviado)
            )
        ]
        custo = s.scalar(
            select(func.sum(Extracao.custo_usd)).join(Documento).where(Documento.tema_id == id_)
        )
        return {
            "documentos": len(docs), "paginas": sum(d.paginas for d in docs), "situacoes": contagem,
            "custo_usd": custo or 0.0, "gasto_do_mes_usd": gastos.do_mes(s),
            "variaveis": [{"chave": k, **v} for k, v in por_variavel.items()],
            "mapa": mapa[:200], "comparacao": comparacao,
        }


# --------------------------------------------------------------------------- #
# Regras
# --------------------------------------------------------------------------- #
class RegraNova(Corpo):
    nome: str = Field(min_length=1, max_length=160)
    descricao: str = ""
    codigo: str
    ativa: bool = True


class PedidoDeRegra(Corpo):
    pedido: str = Field(min_length=5, max_length=2000, description="a regra em português")


class Codigo(Corpo):
    codigo: str


def _regra(r: Regra) -> dict:
    return {"id": r.id, "tema_id": r.tema_id, "nome": r.nome, "descricao": r.descricao,
            "codigo": r.codigo, "ativa": r.ativa, "criado_em": iso(r.criado_em)}


def _conferir(codigo: str) -> None:
    try:
        regras.conferir_codigo(codigo)
    except regras.RegraRecusada as e:
        raise HTTPException(422, str(e)) from e


@rotas.get("/temas/{id_}/regras")
def listar_regras(id_: int) -> list[dict]:
    with banco.ler() as s:
        return [_regra(r) for r in s.scalars(select(Regra).where(Regra.tema_id == id_).order_by(Regra.id))]


@rotas.post("/temas/{id_}/regras", status_code=201)
def criar_regra(id_: int, c: RegraNova) -> dict:
    _conferir(c.codigo)
    with banco.escrever() as s:
        buscar(s, Tema, id_, "Tema")
        r = Regra(tema_id=id_, **c.model_dump())
        s.add(r)
        s.flush()
        return _regra(r)


@rotas.put("/regras/{id_}")
def mudar_regra(id_: int, c: RegraNova) -> dict:
    _conferir(c.codigo)
    with banco.escrever() as s:
        r = buscar(s, Regra, id_, "Regra")
        for k, v in c.model_dump().items():
            setattr(r, k, v)
        return _regra(r)


@rotas.delete("/regras/{id_}", status_code=204)
def apagar_regra(id_: int) -> None:
    with banco.escrever() as s:
        s.delete(buscar(s, Regra, id_, "Regra"))


@rotas.post("/temas/{id_}/regras/gerar")
def gerar_regra(id_: int, c: PedidoDeRegra) -> dict:
    """Escreve o código a partir do pedido em português. Não grava."""
    with banco.ler() as s:
        d = dicionario_ativo(s, id_)
    if d is None:
        raise HTTPException(409, "Crie o dicionário do tema antes das regras.")
    return assistente.propor_regra(c.pedido, d.esquema)


def _dados(s: Session, tema_id: int) -> list[dict]:
    return [{"id": e.documento_id, "nome": e.documento.nome, "dados": corrigida(e)} for e in ultimas(s, tema_id)]


def _rodar(docs: list[dict], lista: list[dict]) -> list[dict]:
    """Sempre com o banco já fechado: uma leitura aberta impede qualquer gravação, e
    regra lenta faria a fila perder extração paga."""
    nomes = {d["id"]: d["nome"] for d in docs}
    resultados = regras.rodar(lista, docs)
    for r in resultados:
        for a in r["achados"]:
            a["nome"] = nomes[a["documento"]]
    return resultados


@rotas.post("/temas/{id_}/regras/testar")
def testar_regra(id_: int, c: Codigo) -> dict:
    _conferir(c.codigo)
    with banco.ler() as s:
        docs = _dados(s, id_)
    return _rodar(docs, [{"id": 0, "codigo": c.codigo}])[0]


@rotas.get("/temas/{id_}/inconsistencias")
def inconsistencias(id_: int) -> dict:
    """Roda as regras ativas sobre a última extração de cada documento, já corrigida."""
    with banco.ler() as s:
        ativas = list(s.scalars(select(Regra).where(Regra.tema_id == id_, Regra.ativa).order_by(Regra.id)))
        docs = _dados(s, id_)
    resultado = {r["regra"]: r for r in _rodar(docs, [{"id": r.id, "codigo": r.codigo} for r in ativas])}
    itens = [_regra(r) | {"achados": resultado[r.id]["achados"], "erro": resultado[r.id]["erro"]} for r in ativas]
    return {"documentos": len(docs), "regras": itens, "total": sum(len(i["achados"]) for i in itens)}


# --------------------------------------------------------------------------- #
# Exportação
# --------------------------------------------------------------------------- #
@rotas.get("/temas/{id_}/exportar")
def exportar(
    id_: int, formato: Literal["xlsx", "csv", "json"] = "xlsx",
    dicionario_id: Annotated[int | None, Query(description="padrão: a versão ativa")] = None,
    so_revisados: bool = False,
) -> Response:
    """Os dados, com as correções aplicadas. O csv vem num .zip, um arquivo por tabela."""
    with banco.ler() as s:
        tema = buscar(s, Tema, id_, "Tema")
        d = s.get(Dicionario, dicionario_id) if dicionario_id else dicionario_ativo(s, id_)
        if d is None or d.tema_id != id_:
            raise HTTPException(409, "Este tema ainda não tem dicionário.")
        registros = []
        for e in ultimas(s, id_, d.id):
            n = len(e.avaliacoes)
            completo = n >= e.total_variaveis > 0
            if so_revisados and not completo:
                continue
            registros.append({
                "arquivo": e.documento.nome, "documento": e.documento_id, "paginas": e.documento.paginas, "modelo": e.modelo,
                "versao_dicionario": d.numero,
                "situacao_revisao": "completa" if completo else ("parcial" if n else "não revisado"),
                "variaveis_avaliadas": n, "variaveis_total": e.total_variaveis,
                "enviado_como": "PDF original" if e.enviado == "original" else "texto", "texto_lido_pct": round(100 * e.caracteres_usados / max(e.caracteres_totais, 1), 1),
                "avisos": e.avisos, "tokens_entrada": e.tokens_entrada, "tokens_saida": e.tokens_saida,
                "custo_usd": e.custo_usd, "extraido_em": e.criado_em, "saida": corrigida(e),
            })
        nome, esquema = tema.nome, d.esquema
        extraidos = select(func.count(func.distinct(Extracao.documento_id))).join(Documento).where(
            Documento.tema_id == id_)
        de_outra_versao = s.scalar(extraidos) - s.scalar(extraidos.where(Extracao.dicionario_id == d.id))
    if not registros:
        raise HTTPException(409, "Não há extrações desta versão do dicionário para exportar.")
    fazer, tipo, ext = {
        "xlsx": (planilha.para_excel, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"),
        "csv": (planilha.para_csv, "application/zip", "zip"),
        "json": (planilha.para_json, "application/json", "json"),
    }[formato]
    limpo = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    limpo = re.sub(r"[^A-Za-z0-9]+", "-", limpo).strip("-").lower() or "tema"
    return Response(fazer(esquema, registros), media_type=tipo, headers={
        "Content-Disposition": f'attachment; filename="verum-{limpo}-{date.today()}.{ext}"',
        "X-Verum-Documentos": str(len(registros)), "X-Verum-De-Outra-Versao": str(de_outra_versao)})
