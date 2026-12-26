"""Configurações, chaves, armazenamento e diagnóstico."""

from __future__ import annotations

import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import Field
from sqlalchemy import func, select

from verum import (
    __version__,
    armazenamento,
    banco,
    catalogo,
    chaves,
    copias,
    exemplos,
    gastos,
    precos,
    preferencias,
    provedores,
)
from verum.api.comum import Corpo
from verum.config import config
from verum.fila import fila
from verum.modelos import Documento, Tarefa, Tema

rotas = APIRouter(tags=["sistema"])
estado: dict[str, str] = {"aviso": ""}


class Preco(Corpo):
    entrada: float = Field(ge=0, description="US$ por milhão de tokens de entrada")
    saida: float = Field(ge=0)


class Preferencias(Corpo):
    provedor: Literal["", "openai", "anthropic", "gemini", "compativel", "demo"] | None = None
    modelo: str | None = Field(None, max_length=120)
    esforco: Literal["", "low", "medium", "high"] | None = None
    envio: Literal["texto", "digitalizados", "original"] | None = Field(
        None, description="texto (com OCR), digitalizados (só eles vão como PDF, sem OCR) ou original (todos)")
    paralelismo: int | None = Field(None, ge=1, le=16)
    teto_mensal_usd: float | None = Field(None, ge=0, description="0 desliga o teto")
    precos: dict[str, Preco] | None = None
    janelas: dict[str, Annotated[int, Field(ge=2_000, le=10_000_000)]] | None = None


class Chave(Corpo):
    chave: str = ""
    url: str = Field("", pattern=r"^(https?://\S+)?$", description="só para servidor compatível")


@rotas.get("/saude")
def saude() -> dict:
    return {"ok": True, "versao": __version__}


@rotas.get("/configuracoes")
def ver_configuracoes() -> dict:
    with banco.ler() as s:
        prefs, gasto = preferencias.todas(s), gastos.do_mes(s)
        temas = s.scalar(select(func.count()).select_from(Tema))
    return {
        "versao": __version__, "preferencias": prefs, "gasto_do_mes_usd": gasto, "temas": temas,
        "aviso": estado["aviso"] or copias.problema,
        "sumiria_com_o_conteiner": armazenamento.sumiria_com_o_conteiner(),
        "provedores": [
            {"id": p, "nome": nome, "disponivel": provedores.disponivel(p),
             "fonte_dos_precos": catalogo.FONTES.get(p, ""),
             "chave": chaves.resumo(p) if p != "demo" else None,
             "modelos": [
                 {"id": m.id, "nome": m.nome, "janela": m.janela, "dica": m.dica,
                  "entrada_usd": f.entrada if f else None, "saida_usd": f.saida if f else None}
                 for m in catalogo.MODELOS if m.provedor == p
                 for f in [catalogo.faixa(p, m.id, 0, precos=prefs["precos"])]
             ]}
            for p, nome in provedores.NOMES.items()
        ],
        "precos_conferidos_em": catalogo.CONFERIDO_EM,
    }


@rotas.get("/precos")
def ver_preco(provedor: str, modelo: str) -> dict:
    """Preço e janela de um modelo. Se for desconhecido, procura nas tabelas públicas."""
    conhecido = catalogo.modelo(provedor, modelo)
    achado = None if conhecido else precos.garantir(provedor, modelo)
    f = catalogo.faixa(provedor, modelo, 0)
    return {
        "entrada_usd": f.entrada if f else None, "saida_usd": f.saida if f else None,
        "janela": catalogo.janela(provedor, modelo),
        "fonte": "oficial" if conhecido else achado["fonte"] if achado else "",
        "conferido_em": catalogo.CONFERIDO_EM if conhecido else precos.conferido_em() if achado else "",
    }


@rotas.patch("/configuracoes")
def mudar_configuracoes(c: Preferencias) -> dict:
    novas: dict[str, Any] = {k: v for k, v in c.model_dump().items() if v is not None}
    with banco.escrever() as s:
        antes = preferencias.todas(s)["envio"]
        preferencias.mudar(s, novas)
        s.flush()
        if novas.get("envio", "texto") not in ("texto", antes):
            # o digitalizado em que o OCR não achou nada é justo o que o PDF original salva
            for d in s.scalars(select(Documento).where(Documento.situacao_texto == "erro")):
                d.situacao_texto, d.erro_texto = "aguardando", ""
                s.add(Tarefa(tipo="texto", documento_id=d.id))
        saida = preferencias.todas(s)
    fila.acordar()
    return saida


def _provedor(nome: str) -> None:
    if nome not in chaves.VARIAVEIS:
        raise HTTPException(404, "Provedor desconhecido.")


@rotas.put("/chaves/{provedor}")
def guardar_chave(provedor: str, c: Chave) -> dict:
    """Guarda a chave. Ela nunca é devolvida: só os quatro últimos caracteres."""
    _provedor(provedor)
    if provedor == "compativel" and not c.url:
        raise HTTPException(422, "Informe o endereço do servidor, como http://host.docker.internal:11434/v1.")
    if provedor != "compativel" and len(c.chave) < 12:
        raise HTTPException(422, "Esta chave parece incompleta.")
    chaves.guardar(provedor, c.chave, c.url if provedor == "compativel" else "")
    return chaves.resumo(provedor)


@rotas.delete("/chaves/{provedor}")
def apagar_chave(provedor: str) -> dict:
    _provedor(provedor)
    chaves.guardar(provedor, None)
    return chaves.resumo(provedor)


@rotas.post("/chaves/{provedor}/testar")
def testar_chave(provedor: str) -> dict:
    """Confere a chave listando os modelos que ela alcança. Não gasta nada."""
    _provedor(provedor)
    try:
        return {"ok": True, "mensagem": "", "modelos": provedores.listar_modelos(provedor)}
    except provedores.ErroDoProvedor as e:
        return {"ok": False, "mensagem": e.mensagem, "modelos": []}


# --------------------------------------------------------------------------- #
# Armazenamento
# --------------------------------------------------------------------------- #
@rotas.get("/armazenamento")
def ver_armazenamento() -> dict:
    disco = shutil.disk_usage(armazenamento.raiz())
    return {
        "pasta": str(armazenamento.raiz().resolve()), "no_docker": config().no_docker,
        "banco": banco.caminho().stat().st_size,
        "documentos": armazenamento.tamanho_da_pasta(armazenamento.pasta("documentos")),
        "copias": armazenamento.tamanho_da_pasta(armazenamento.pasta("copias")),
        "lixeira": armazenamento.tamanho_da_pasta(armazenamento.pasta("lixeira")),
        "disco_livre": disco.free, "disco_total": disco.total,
        "copias_automaticas": copias.listar(),
    }


@rotas.get("/armazenamento/copia.zip")
def baixar_copia() -> StreamingResponse:
    """Cópia completa: banco, PDFs e textos. Sem as chaves."""
    nome = f"verum-copia-{datetime.now():%Y-%m-%d-%H%M}.zip"
    return StreamingResponse(copias.completa(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="{nome}"'})


def _restaurar(fazer, *args) -> dict:
    try:
        saida = fazer(*args)
    except copias.CopiaInvalida as e:
        raise HTTPException(422, str(e)) from e
    except armazenamento.ArquivoRecusado as e:
        raise HTTPException(507, str(e)) from e
    except (TimeoutError, RuntimeError) as e:
        raise HTTPException(409, str(e)) from e
    except (sqlite3.DatabaseError, OSError) as e:
        raise HTTPException(507, f"A restauração falhou e nada mudou. ({e})") from e
    estado["aviso"] = ""
    fila.retomar()
    return saida


@rotas.post("/armazenamento/restaurar")
def restaurar(arquivo: Annotated[UploadFile, File()]) -> dict:
    """Troca tudo pelo conteúdo de uma cópia completa. O que havia fica em ``copias/``."""
    return _restaurar(copias.restaurar_completa, arquivo.file)


@rotas.post("/armazenamento/copias", status_code=201)
def copiar_agora() -> dict:
    try:
        return {"nome": copias.fazer("manual").name}
    except copias.BancoComDefeito as e:
        raise HTTPException(500, str(e)) from e
    except (sqlite3.DatabaseError, banco.BancoInacessivel, OSError) as e:
        raise HTTPException(507, f"Não consegui fazer a cópia. Confira o espaço livre no disco. ({e})") from e


@rotas.post("/armazenamento/copias/{nome}/restaurar")
def voltar_copia(nome: str) -> dict:
    return _restaurar(copias.restaurar_banco, nome)


@rotas.get("/diagnostico")
def diagnostico() -> dict:
    """Confere o que costuma dar errado. Cada item diz o que fazer."""
    itens: list[dict] = []

    def item(nome: str, ok: bool, detalhe: str, grave: bool = True) -> None:
        itens.append({"nome": nome, "estado": "ok" if ok else ("erro" if grave else "aviso"), "detalhe": detalhe})

    sumiria = armazenamento.sumiria_com_o_conteiner()
    item("Pasta de dados", not sumiria,
         "Os dados estão DENTRO do contêiner e somem quando ele for recriado. Monte uma pasta em /dados "
         "(veja compose.yaml)." if sumiria else f"{armazenamento.raiz().resolve()}")
    if armazenamento.em_rede():
        item("Disco de rede", False, "A pasta está num disco de rede. O SQLite pode se corromper ali. "
                                     "Prefira um disco do próprio computador.", grave=False)
    livre = shutil.disk_usage(armazenamento.raiz()).free
    item("Espaço livre", livre > 2e9, f"{livre / 1e9:.1f} GB", grave=livre < 5e8)
    try:
        problema = banco.integro(banco.caminho())
    except banco.BancoInacessivel as e:
        problema = str(e)
    item("Banco de dados", not problema, problema or "íntegro")
    with banco.ler() as s:
        ids = list(s.scalars(select(Documento.id)))
        prefs = preferencias.todas(s)
    faltam = [i for i in ids if armazenamento.pdf(i) is None]
    item("Arquivos dos documentos", not faltam,
         f"{len(faltam)} de {len(ids)} documentos estão sem o PDF." if faltam else f"{len(ids)} documentos, todos com PDF")
    ultima = next(iter(copias.listar()), None)
    item("Cópia automática", ultima is not None,
         f"última em {ultima['criada_em'][:16].replace('T', ' ')}" if ultima else "Ainda não houve nenhuma.", grave=False)
    try:
        r = subprocess.run([config().tesseract, "--list-langs"], capture_output=True, text=True, timeout=15)
        tem = "por" in r.stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        tem = False
    item("Leitura de digitalizados (OCR)", tem, "Tesseract em português" if tem else
         "Tesseract em português não encontrado. PDFs digitalizados não serão lidos.", grave=False)
    pronto = bool(prefs["provedor"]) and provedores.disponivel(prefs["provedor"])
    item("Modelo de IA", pronto, f"{prefs['provedor']}: {prefs['modelo']}" if pronto else
         "Nenhuma chave configurada, ou nenhum modelo escolhido.", grave=False)
    pior = "erro" if any(i["estado"] == "erro" for i in itens) else (
        "aviso" if any(i["estado"] == "aviso" for i in itens) else "ok")
    return {"versao": __version__, "estado": pior, "itens": itens}


@rotas.post("/exemplos", status_code=201)
def carregar_exemplos() -> dict:
    """Cria um tema com documentos fictícios, para conhecer a ferramenta sem chave."""
    return exemplos.carregar()


def interface() -> Path:
    return config().interface
