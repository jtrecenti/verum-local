"""Documentos: enviar, importar, ler e excluir."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, BinaryIO

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from verum import armazenamento, banco, texto
from verum.api.comum import Corpo, buscar, iso
from verum.fila import ABERTAS, fila
from verum.modelos import Avaliacao, Documento, Extracao, Tarefa, Tema

rotas = APIRouter(tags=["documentos"])


class Importacao(Corpo):
    tema_id: int


class Releitura(Corpo):
    forcar_ocr: bool = True


def situacoes(s: Session, docs: list[Documento]) -> dict[str, dict]:
    """Em que pé está cada documento, juntando texto, fila, extração e revisão."""
    tema_ids = {d.tema_id for d in docs}
    do_tema = select(Documento.id).where(Documento.tema_id.in_(tema_ids))
    ultimas = (
        select(func.max(Extracao.id)).where(Extracao.documento_id.in_(do_tema)).group_by(Extracao.documento_id)
    )
    extracoes = {
        e.documento_id: e
        for e in s.execute(
            select(Extracao.id, Extracao.documento_id, Extracao.dicionario_id, Extracao.modelo,
                   Extracao.total_variaveis, Extracao.custo_usd, Extracao.criado_em,
                   Extracao.caracteres_usados, Extracao.caracteres_totais)
            .where(Extracao.id.in_(ultimas))
        )
    }
    avaliadas = dict(
        s.execute(
            select(Avaliacao.extracao_id, func.count()).where(Avaliacao.extracao_id.in_(ultimas))
            .group_by(Avaliacao.extracao_id)
        ).all()
    )
    ultima_tarefa = (
        select(func.max(Tarefa.id))
        .where(Tarefa.tipo == "extracao", Tarefa.documento_id.in_(do_tema))
        .group_by(Tarefa.documento_id)
    )
    tarefas = {t.documento_id: t for t in s.scalars(select(Tarefa).where(Tarefa.id.in_(ultima_tarefa)))}

    saida = {}
    for d in docs:
        e, t = extracoes.get(d.id), tarefas.get(d.id)
        revisadas = avaliadas.get(e.id, 0) if e else 0
        erro = ""
        if d.situacao_texto == "erro":
            situacao, erro = "erro", d.erro_texto
        elif t and t.estado == "rodando":
            situacao = "extraindo"
        elif d.situacao_texto != "pronto":
            situacao = "lendo"
        elif t and t.estado == "pendente":
            situacao, erro = "na_fila", t.erro
        elif t and t.estado in ("erro", "cancelada") and (not e or t.terminado_em > e.criado_em):
            situacao, erro = ("erro" if t.estado == "erro" else "aguardando"), t.erro
        elif not e:
            situacao = "aguardando"
        elif e.total_variaveis and revisadas >= e.total_variaveis:
            situacao = "revisado"
        else:
            situacao = "em_revisao" if revisadas else "extraido"
        saida[d.id] = {
            "situacao": situacao, "erro": erro, "tarefa_id": t.id if t else None,
            "extracao": {
                "id": e.id, "dicionario_id": e.dicionario_id, "modelo": e.modelo,
                "variaveis": e.total_variaveis, "avaliadas": revisadas, "custo_usd": e.custo_usd,
                "criado_em": iso(e.criado_em),
                "cortado": e.caracteres_usados < e.caracteres_totais,
            } if e else None,
        }
    return saida


def _documento(d: Documento, extra: dict) -> dict:
    return {
        "id": d.id, "tema_id": d.tema_id, "nome": d.nome, "tamanho": d.tamanho, "paginas": d.paginas,
        "situacao_texto": d.situacao_texto, "origem_texto": d.origem_texto,
        "caracteres": d.caracteres, "criado_em": iso(d.criado_em), **extra,
    }


def guardar(tema_id: int, nome: str, entrada: BinaryIO) -> dict:
    """Guarda um PDF e o põe na fila de leitura. Repetido no mesmo tema não entra."""
    parcial, sha, tamanho = armazenamento.receber(entrada)
    try:
        paginas = texto.contar_paginas(parcial)
        with banco.escrever() as s:
            tema = buscar(s, Tema, tema_id, "Tema")
            repetido = s.scalar(
                select(Documento).where(Documento.tema_id == tema.id, Documento.sha256 == sha)
            )
            if repetido and armazenamento.pdf(repetido.id) is None:
                # o documento existe e o PDF dele sumiu da pasta: este é o que faltava
                armazenamento.instalar(parcial, repetido.id, repetido.nome)
                if repetido.situacao_texto == "erro" or not armazenamento.ler_texto(repetido.id):
                    repetido.situacao_texto, repetido.erro_texto = "aguardando", ""
                    s.add(Tarefa(tipo="texto", documento_id=repetido.id))
                return {"nome": nome, "id": repetido.id, "resultado": "incluido",
                        "mensagem": f"O PDF que faltava em {repetido.nome} voltou para o lugar."}
            if repetido:
                parcial.unlink()
                return {"nome": nome, "id": repetido.id, "resultado": "repetido",
                        "mensagem": f"Este arquivo já está no tema, como {repetido.nome}."}
            d = Documento(tema_id=tema.id, nome=armazenamento.nome_seguro(nome), sha256=sha,
                          tamanho=tamanho, paginas=paginas)
            s.add(d)
            s.flush()
            s.add(Tarefa(tipo="texto", documento_id=d.id))
            s.flush()
            # por último: se o banco recusar, não sobra pasta órfã
            armazenamento.instalar(parcial, d.id, nome)
            saida = {"nome": d.nome, "id": d.id, "resultado": "incluido", "mensagem": ""}
    finally:
        parcial.unlink(missing_ok=True)
    fila.acordar()
    return saida


def _tentar(tema_id: int, nome: str, entrada: BinaryIO) -> dict:
    try:
        return guardar(tema_id, nome, entrada)
    except (armazenamento.ArquivoRecusado, texto.PdfRuim) as e:
        return {"nome": nome, "id": None, "resultado": "recusado", "mensagem": str(e)}


@rotas.get("/documentos")
def listar(
    tema_id: int, busca: str = "", situacao: str = "",
    pagina: Annotated[int, Query(ge=1)] = 1, por_pagina: Annotated[int, Query(ge=1, le=1000)] = 50,
) -> dict:
    with banco.ler() as s:
        buscar(s, Tema, tema_id, "Tema")
        q = select(Documento).where(Documento.tema_id == tema_id)
        docs = list(s.scalars(q.order_by(Documento.nome, Documento.criado_em)))
        extras = situacoes(s, docs)
        contagem: dict[str, int] = {}
        for x in extras.values():
            contagem[x["situacao"]] = contagem.get(x["situacao"], 0) + 1
        # A contagem é do tema inteiro: é dela que a tela sabe se há documentos e se algo está andando.
        if busca:
            docs = [d for d in docs if busca.casefold() in d.nome.casefold()]
        if situacao:
            docs = [d for d in docs if extras[d.id]["situacao"] == situacao]
        inicio = (pagina - 1) * por_pagina
        return {
            "total": len(docs), "contagem": contagem,
            "itens": [_documento(d, extras[d.id]) for d in docs[inicio : inicio + por_pagina]],
        }


@rotas.post("/documentos", status_code=201)
def enviar(tema_id: Annotated[int, Form()], arquivos: Annotated[list[UploadFile], File()]) -> list[dict]:
    """Um item por arquivo, com ``resultado``: incluido, repetido ou recusado."""
    with banco.ler() as s:
        buscar(s, Tema, tema_id, "Tema")
    return [_tentar(tema_id, a.filename or "documento.pdf", a.file) for a in arquivos]


@rotas.get("/entrada")
def ver_entrada() -> dict:
    achados = armazenamento.pdfs_na_entrada()
    return {"total": len(achados), "arquivos": [p.name for p in achados[:50]]}


@rotas.post("/entrada/importar")
def importar(c: Importacao) -> list[dict]:
    """Traz para o tema os PDFs da pasta ``entrada``. O que entrou sai de lá."""
    with banco.ler() as s:
        buscar(s, Tema, c.tema_id, "Tema")
    saida = []
    for p in armazenamento.pdfs_na_entrada():
        with p.open("rb") as f:
            r = _tentar(c.tema_id, armazenamento.nome_da_entrada(p), f)
        if r["resultado"] != "recusado":
            try:
                p.unlink()
            except OSError:
                r["mensagem"] += " Não consegui tirar o arquivo da pasta de entrada."
        saida.append(r)
    return saida


@rotas.get("/documentos/{id_}")
def ver(id_: str) -> dict:
    with banco.ler() as s:
        d = buscar(s, Documento, id_, "Documento")
        q = select(Extracao).where(Extracao.documento_id == id_).order_by(Extracao.id.desc())
        return _documento(d, situacoes(s, [d])[d.id]) | {
            "extracoes": [
                {"id": e.id, "modelo": e.modelo, "versao": e.dicionario.numero,
                 "criado_em": iso(e.criado_em), "custo_usd": e.custo_usd}
                for e in s.scalars(q)
            ]
        }


@rotas.delete("/documentos/{id_}", status_code=204)
def excluir(id_: str) -> None:
    """Exclui o documento, as extrações e as revisões. O PDF fica 30 dias na lixeira."""
    with banco.escrever() as s:
        d = buscar(s, Documento, id_, "Documento")
        nome, tema = d.nome, d.tema.nome
        s.delete(d)
    armazenamento.jogar_fora(id_, {"nome": nome, "tema": tema})


@rotas.post("/documentos/{id_}/reler", status_code=202)
def reler(id_: str, c: Releitura) -> dict:
    """Lê o texto de novo. Com ``forcar_ocr``, ignora o texto que veio no PDF."""
    with banco.escrever() as s:
        d = buscar(s, Documento, id_, "Documento")
        if s.scalar(
            select(Tarefa.id).where(Tarefa.documento_id == id_, Tarefa.estado.in_(ABERTAS))
        ):
            raise HTTPException(409, "Este documento já está sendo processado.")
        d.situacao_texto, d.erro_texto = "aguardando", ""
        s.add(Tarefa(tipo="texto", documento_id=id_, forcar_ocr=c.forcar_ocr))
    fila.acordar()
    return {"ok": True}


def _pdf(id_: str) -> tuple[Path, str]:
    with banco.ler() as s:
        d = buscar(s, Documento, id_, "Documento")
    arquivo = armazenamento.pdf(d.id)
    if arquivo is None:
        raise HTTPException(410, "O arquivo PDF não está mais na pasta de dados.")
    return arquivo, d.nome


@rotas.get("/documentos/{id_}/texto", response_class=PlainTextResponse)
def ver_texto(id_: str) -> str:
    with banco.ler() as s:
        buscar(s, Documento, id_, "Documento")
    return armazenamento.ler_texto(id_)


@rotas.get("/documentos/{id_}/pdf")
def baixar_pdf(id_: str) -> FileResponse:
    arquivo, nome = _pdf(id_)
    return FileResponse(arquivo, media_type="application/pdf", filename=nome)


@rotas.get("/documentos/{id_}/paginas/{n}.png")
def ver_pagina(id_: str, n: int, largura: Annotated[int, Query(ge=100, le=2400)] = 1200) -> Response:
    """A página em imagem. Assim nenhum PDF de fora é aberto dentro do navegador."""
    arquivo, _ = _pdf(id_)
    try:
        imagem = texto.desenhar(arquivo, n - 1, largura=largura)
    except IndexError as e:
        raise HTTPException(404, "Esta página não existe.") from e
    except texto.PdfRuim as e:
        raise HTTPException(422, str(e)) from e
    return Response(imagem, media_type="image/png",
                    headers={"Cache-Control": "private, max-age=86400, immutable"})


@rotas.get("/documentos/{id_}/paginas/{n}/trecho")
def onde_esta(id_: str, n: int, texto_citado: Annotated[str, Query(alias="texto", max_length=5000)]) -> list[dict]:
    arquivo, _ = _pdf(id_)
    try:
        return texto.onde(arquivo, n - 1, texto_citado)
    except texto.PdfRuim:
        return []
