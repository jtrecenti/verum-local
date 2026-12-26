"""Extração em lote e revisão."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from verum import banco, catalogo, gastos, precos, preferencias, provedores
from verum.api.comum import Corpo, buscar, iso
from verum.api.documentos import situacoes
from verum.api.temas import dicionario_ativo
from verum.extrair import estimar_tokens, vai_original
from verum.fila import ABERTAS, fila, interromper, ultima_extracao
from verum.modelos import Avaliacao, Dicionario, Documento, Extracao, Lote, Tarefa, Tema, agora
from verum.nucleo import esquema as esq
from verum.nucleo.corte import CARACTERES_POR_TOKEN
from verum.nucleo.revisao import achatar

rotas = APIRouter(tags=["extração e revisão"])
FALTA_EXTRAIR = {"aguardando", "erro", "lendo"}


class PedidoDeLote(Corpo):
    tema_id: int
    documentos: list[str] | Literal["pendentes", "todos"] = Field(
        "pendentes", description="ids, 'pendentes' (sem extração ou com erro) ou 'todos'"
    )
    dicionario_id: int | None = Field(None, description="padrão: a versão ativa do tema")
    provedor: str | None = None
    modelo: str | None = None
    esforco: Literal["", "low", "medium", "high"] | None = None
    envio: Literal["texto", "digitalizados", "original"] | None = None


class Julgamento(Corpo):
    caminho: str
    resultado: Literal["correto", "parcial", "incorreto"] | None = Field(
        description="null desfaz a avaliação"
    )
    valor_corrigido: Any = None
    tem_correcao: bool = Field(False, description="true mesmo quando o certo é ficar vazio")
    nota: str = ""


def _conhecer_preco(p: PedidoDeLote) -> None:
    """Antes de abrir o banco: a busca pode levar segundos, e a escrita travaria todo mundo."""
    with banco.ler() as s:
        prefs = preferencias.todas(s)
    provedor, modelo = p.provedor or prefs["provedor"], p.modelo or prefs["modelo"]
    if not catalogo.modelo(provedor, modelo):
        precos.garantir(provedor, modelo)


def _preparar(s: Session, p: PedidoDeLote) -> tuple[list[Documento], Dicionario, dict]:
    buscar(s, Tema, p.tema_id, "Tema")
    d = buscar(s, Dicionario, p.dicionario_id, "Dicionário") if p.dicionario_id else dicionario_ativo(s, p.tema_id)
    if d is None or d.tema_id != p.tema_id:
        raise HTTPException(409, "Este tema ainda não tem dicionário. Crie um antes de extrair.")
    prefs = preferencias.todas(s)
    prefs["provedor"] = p.provedor or prefs["provedor"]
    prefs["modelo"] = p.modelo or prefs["modelo"]
    prefs["esforco"] = prefs["esforco"] if p.esforco is None else p.esforco
    prefs["envio"] = p.envio or prefs["envio"]
    if not prefs["provedor"] or not prefs["modelo"]:
        raise HTTPException(409, "Escolha um modelo de IA em Configurações, ou informe provedor e modelo.")
    if prefs["provedor"] not in provedores.ADAPTADORES:
        raise HTTPException(422, "Provedor desconhecido.")
    docs = list(s.scalars(select(Documento).where(Documento.tema_id == p.tema_id).order_by(Documento.nome)))
    if isinstance(p.documentos, list):
        pedidos = set(p.documentos)
        docs = [x for x in docs if x.id in pedidos]
        if len(docs) < len(pedidos):
            raise HTTPException(404, "Algum dos documentos não existe neste tema.")
    else:
        sit = situacoes(s, docs)
        docs = [
            x for x in docs
            if p.documentos == "todos"
            or (sit[x.id]["situacao"] in FALTA_EXTRAIR and not sit[x.id]["extracao"])
            or (sit[x.id]["situacao"] == "erro")
        ]
    ocupados = set(
        s.scalars(select(Tarefa.documento_id).where(Tarefa.tipo == "extracao", Tarefa.estado.in_(ABERTAS)))
    )
    # documento sem texto legível não tem o que extrair
    return [x for x in docs if x.id not in ocupados and x.situacao_texto != "erro"], d, prefs


@rotas.post("/lotes/estimar")
def estimar(p: PedidoDeLote) -> dict:
    """Quanto deve custar, antes de gastar."""
    _conhecer_preco(p)
    with banco.ler() as s:
        docs, d, prefs = _preparar(s, p)
        provedor, modelo = prefs["provedor"], prefs["modelo"]
        janela = catalogo.janela(provedor, modelo, prefs["janelas"])
        # com extrações iguais já feitas, a conta sai do que elas custaram de verdade
        medidas = {
            enviado: (chars, pags, entrada, saida)
            for enviado, n, chars, pags, entrada, saida in s.execute(
                select(Extracao.enviado, func.count(), func.sum(Extracao.caracteres_usados),
                       func.sum(Documento.paginas), func.sum(Extracao.tokens_entrada),
                       func.avg(Extracao.tokens_saida))
                .join(Documento)
                .where(Extracao.dicionario_id == d.id, Extracao.modelo == modelo)
                .group_by(Extracao.enviado)
            ) if n >= 3 and chars and pags
        }
        originais = 0
        medido = True
        custo: float | None = 0.0
        tokens = 0
        for doc in docs:
            limite = int(janela * CARACTERES_POR_TOKEN)
            original = vai_original(prefs["envio"], provedor, doc.origem_texto)
            originais += original
            # sem OCR ainda, o texto guardado não diz o tamanho do que vai ser lido
            sabido = doc.caracteres if doc.origem_texto != "sem_ocr" else 0
            caracteres = min(sabido or doc.paginas * 2_500, limite)
            if m := medidas.get("original" if original else "texto"):
                chars, pags, entrada, saida = m
                ent = int(doc.paginas * entrada / pags if original else caracteres * entrada / chars)
                sai = int(saida)
            else:
                medido = False
                ent, sai = estimar_tokens(d.esquema, caracteres, provedor, paginas=doc.paginas if original else 0)
            preco = catalogo.custo(provedor, modelo, ent, sai, precos=prefs["precos"])
            custo = None if custo is None or preco is None else custo + preco
            tokens += ent + sai
        gasto, teto = gastos.do_mes(s), prefs["teto_mensal_usd"]
        return {
            "documentos": len(docs), "provedor": provedor, "modelo": modelo,
            "versao_dicionario": d.numero, "tokens": tokens, "custo_usd": custo,
            "originais": originais, "base": "medido" if medido and docs else "estimado",
            "leituras_por_documento": esq.leituras_por_documento(d.esquema, provedor),
            "gasto_do_mes_usd": gasto, "teto_mensal_usd": teto,
            "passa_do_teto": bool(teto and custo and gasto + custo > teto),
            "sai_da_maquina": provedor not in ("demo", "compativel"),
            "pronto": provedores.disponivel(provedor),
        }


@rotas.post("/lotes", status_code=202)
def criar_lote(p: PedidoDeLote) -> dict:
    _conhecer_preco(p)
    with banco.escrever() as s:
        docs, d, prefs = _preparar(s, p)
        if not provedores.disponivel(prefs["provedor"]):
            raise HTTPException(
                409, f"Falta a chave de {provedores.NOMES[prefs['provedor']]}. Configure em Configurações."
            )
        if not docs:
            raise HTTPException(409, "Não há documentos para extrair nesta seleção. Os já extraídos, mesmo com um dicionário "
                                "anterior, só são refeitos se você pedir (na tela, marque-os; no terminal, --todos).")
        lote = Lote(tema_id=p.tema_id, dicionario_id=d.id, provedor=prefs["provedor"],
                    modelo=prefs["modelo"], esforco=prefs["esforco"], envio=prefs["envio"])
        s.add(lote)
        s.flush()
        s.add_all(Tarefa(tipo="extracao", documento_id=x.id, lote_id=lote.id) for x in docs)
        saida = {"id": lote.id, "documentos": len(docs)}
    fila.acordar()
    return saida


def _lote(s: Session, x: Lote) -> dict:
    estados = dict(
        s.execute(select(Tarefa.estado, func.count()).where(Tarefa.lote_id == x.id).group_by(Tarefa.estado)).all()
    )
    aguardando = s.scalar(
        select(Tarefa.erro).where(Tarefa.lote_id == x.id, Tarefa.estado == "pendente", Tarefa.erro != "").limit(1)
    )
    return {
        "id": x.id, "tema_id": x.tema_id, "provedor": x.provedor, "modelo": x.modelo,
        "versao_dicionario": x.dicionario.numero, "criado_em": iso(x.criado_em),
        "interrompido": x.interrompido, "aguardando": aguardando or "",
        "total": sum(estados.values()), **{e: estados.get(e, 0) for e in
        ("pendente", "rodando", "feita", "erro", "cancelada")},
        "terminado": not any(estados.get(e) for e in ABERTAS),
    }


@rotas.get("/lotes")
def listar_lotes(tema_id: int | None = None, limite: int = 20) -> list[dict]:
    with banco.ler() as s:
        q = select(Lote).order_by(Lote.id.desc()).limit(min(limite, 200))
        return [_lote(s, x) for x in s.scalars(q.where(Lote.tema_id == tema_id) if tema_id else q)]


@rotas.get("/lotes/{id_}")
def ver_lote(id_: int) -> dict:
    with banco.ler() as s:
        x = buscar(s, Lote, id_, "Lote")
        q = (
            select(Tarefa.id, Documento.id, Documento.nome, Tarefa.erro)
            .join(Documento).where(Tarefa.lote_id == id_, Tarefa.estado == "erro")
        )
        return _lote(s, x) | {
            "erros": [{"tarefa_id": t, "documento_id": d, "nome": n, "erro": e} for t, d, n, e in s.execute(q)]
        }


@rotas.post("/lotes/{id_}/cancelar")
def cancelar_lote(id_: int) -> dict:
    with banco.escrever() as s:
        x = buscar(s, Lote, id_, "Lote")
        interromper(s, id_, "Cancelado por você.")
        s.refresh(x)
        return _lote(s, x)


@rotas.get("/fila")
def ver_fila() -> dict:
    with banco.ler() as s:
        contas = s.execute(
            select(Tarefa.tipo, Tarefa.estado, func.count()).where(Tarefa.estado.in_(ABERTAS))
            .group_by(Tarefa.tipo, Tarefa.estado)
        ).all()
        com_erro = s.scalar(
            select(func.count()).select_from(Documento).where(Documento.situacao_texto == "erro"))
    saida = {"texto": {"pendente": 0, "rodando": 0}, "extracao": {"pendente": 0, "rodando": 0}}
    for tipo, estado, n in contas:
        saida[tipo][estado] = n
    return saida | {"parada": not contas, "documentos_com_erro": com_erro}


# --------------------------------------------------------------------------- #
# Revisão
# --------------------------------------------------------------------------- #
@rotas.get("/temas/{id_}/revisao")
def a_revisar(id_: int) -> list[dict]:
    """Todos os documentos extraídos do tema, na ordem da lista. É por aqui que se anda na revisão."""
    with banco.ler() as s:
        buscar(s, Tema, id_, "Tema")
        docs = list(s.scalars(
            select(Documento).where(Documento.tema_id == id_).order_by(Documento.nome, Documento.criado_em)))
        extras = situacoes(s, docs)
        return [{"id": d.id, "situacao": extras[d.id]["situacao"]} for d in docs if extras[d.id]["extracao"]]


@rotas.get("/documentos/{id_}/revisao")
def ver_revisao(id_: str, extracao_id: int | None = None) -> dict:
    """As variáveis do documento, com valor, origem, instrução e avaliação."""
    with banco.ler() as s:
        doc = buscar(s, Documento, id_, "Documento")
        q = select(Extracao).where(Extracao.documento_id == id_).order_by(Extracao.id.desc())
        e = s.scalar(q.where(Extracao.id == extracao_id) if extracao_id else q.limit(1))
        if e is None:
            raise HTTPException(404, "Este documento ainda não foi extraído.")
        ultima = s.scalar(select(func.max(Extracao.id)).where(Extracao.documento_id == id_))
        avaliacoes = {a.caminho: a for a in e.avaliacoes}
        variaveis = []
        for x in achatar(e.dicionario.esquema, e.saida):
            a = avaliacoes.get(x["caminho"])
            variaveis.append(x | {"avaliacao": {
                "resultado": a.resultado, "tem_correcao": a.tem_correcao,
                "valor_corrigido": a.valor_corrigido, "nota": a.nota, "derivada": a.derivada,
            } if a else None})
        return {
            "documento": {"id": doc.id, "nome": doc.nome, "paginas": doc.paginas, "tema_id": doc.tema_id},
            "extracao": {
                "id": e.id, "ultima": e.id == ultima, "provedor": e.provedor, "modelo": e.modelo,
                "enviado": e.enviado, "versao_dicionario": e.dicionario.numero, "avisos": e.avisos, "custo_usd": e.custo_usd,
                "tokens_entrada": e.tokens_entrada, "tokens_saida": e.tokens_saida,
                "segundos": e.segundos, "leituras": e.leituras, "criado_em": iso(e.criado_em),
                "caracteres_usados": e.caracteres_usados, "caracteres_totais": e.caracteres_totais,
            },
            "variaveis": variaveis,
        }


def _tipado(linha: dict, valor: Any) -> Any:
    """A correção digitada, no tipo da variável."""
    esquema = {"type": linha["tipo"]} if linha["tipo"] != "enum" else {"enum": linha["opcoes"]}
    if linha["tipo"] == "array":
        if isinstance(valor, str):
            valor = [v.strip() for v in valor.split(";") if v.strip()]
        esquema = {"type": "array", "items": {"enum": linha["opcoes"]} if linha["opcoes"] else {"type": "string"}}
    dados, avisos = esq.normalizar({"type": "object", "properties": {"x": esquema}}, {"x": valor})
    if avisos:
        raise HTTPException(422, f"Valor inválido para {linha['variavel']}: {valor}")
    return dados["x"]


def _a_ultima(s: Session, id_: int) -> Extracao:
    """Avaliar uma extração que já foi substituída seria trabalho que ninguém mais vê."""
    e = buscar(s, Extracao, id_, "Extração")
    if ultima_extracao(s, e.documento_id).id != id_:
        raise HTTPException(409, "O documento foi extraído de novo. Confira o valor novo e avalie outra vez.")
    return e


@rotas.put("/extracoes/{id_}/avaliacoes")
def avaliar(id_: int, itens: list[Julgamento]) -> dict:
    """Grava uma ou várias avaliações. Repetir a mesma chamada não muda nada."""
    with banco.escrever() as s:
        e = _a_ultima(s, id_)
        linhas = {x["caminho"]: x for x in achatar(e.dicionario.esquema, e.saida)}
        for i in itens:
            linha = linhas.get(i.caminho)
            if linha is None:
                raise HTTPException(422, f"A variável {i.caminho} não existe nesta extração.")
            if i.resultado is None:
                s.execute(delete(Avaliacao).where(Avaliacao.extracao_id == id_, Avaliacao.caminho == i.caminho))
                continue
            corrige = i.resultado != "correto" and (i.tem_correcao or i.valor_corrigido not in (None, "", []))
            s.merge(Avaliacao(
                extracao_id=id_, caminho=i.caminho, chave=linha["chave"], resultado=i.resultado,
                tem_correcao=corrige, valor_corrigido=_tipado(linha, i.valor_corrigido) if corrige else None,
                nota=i.nota, derivada=False, criado_em=agora(),
            ))
        s.flush()
        feitas = s.scalar(select(func.count()).select_from(Avaliacao).where(Avaliacao.extracao_id == id_))
        return {"avaliadas": feitas, "variaveis": e.total_variaveis}


@rotas.post("/extracoes/{id_}/aprovar-restantes")
def aprovar(id_: int) -> dict:
    """Marca como correto tudo que ainda não foi avaliado."""
    with banco.escrever() as s:
        e = _a_ultima(s, id_)
        ja = {a.caminho for a in e.avaliacoes}
        faltam = [x for x in achatar(e.dicionario.esquema, e.saida) if x["caminho"] not in ja]
        s.add_all(
            Avaliacao(extracao_id=id_, caminho=x["caminho"], chave=x["chave"], resultado="correto")
            for x in faltam
        )
        return {"aprovadas": len(faltam)}
