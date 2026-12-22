"""O servidor: API em /api e a interface no resto."""

from __future__ import annotations

import fcntl
import logging
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from verum import __version__, armazenamento, banco, copias
from verum.api import analise, documentos, extracoes, sistema, temas
from verum.config import config
from verum.fila import fila

log = logging.getLogger("verum")


class PastaEmUso(RuntimeError):
    pass


def _travar():
    """Dois Verum na mesma pasta estragariam a fila e, em disco de rede, o banco."""
    f = (armazenamento.raiz() / ".trava").open("w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        f.close()
        raise PastaEmUso(
            f"Outro Verum já está usando a pasta {armazenamento.raiz()}. Feche o outro antes."
        ) from e
    return f


def preparar_dados() -> None:
    desfeita = copias.desfazer_restauracao()  # antes de tudo: o resto conta com os dados no lugar
    copias.limpar_restos()
    sistema.estado["aviso"] = " ".join(filter(None, (desfeita, copias.socorrer_banco())))
    atual = banco.caminho()
    if atual.exists():
        versao = banco.versao_do_arquivo(atual)
        if versao and versao not in banco.versoes_conhecidas():
            raise RuntimeError(
                "Estes dados foram gravados por uma versão mais nova do Verum. Atualize o programa. "
                "Nada foi alterado."
            )
        if versao and versao != banco.versao_atual_do_codigo():
            copias.fazer("atualizacao")
    banco.migrar()
    copias.trazer_da_lixeira()


@asynccontextmanager
async def _vida(_: FastAPI):
    armazenamento.raiz().mkdir(parents=True, exist_ok=True)
    trava = _travar()
    try:
        armazenamento.preparar()
        preparar_dados()
        fila.ligar()
        if armazenamento.sumiria_com_o_conteiner():
            log.error("ATENÇÃO: /dados não está montado. Os dados SOMEM quando o contêiner for recriado.")
        log.info("Verum Local %s pronto em http://localhost:%s", __version__, config().porta)
        yield
        fila.desligar()
    finally:
        trava.close()


def _host(valor: str) -> str:
    try:
        return (urlsplit(f"//{valor}").hostname or "").lower()
    except ValueError:
        return ""


class SoDaqui:
    """Sem senha, a proteção é só atender quem fala desta máquina, e de propósito.

    - ``Host``: um site malicioso pode apontar o próprio domínio para 127.0.0.1 (DNS
      rebinding). O navegador manda o domínio dele no Host, e aqui ele é recusado.
    - ``Origin`` e ``Sec-Fetch-Site``: outro site aberto no mesmo navegador não consegue
      mandar pedidos para cá em nome da pessoa.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        cab = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        aceitos = config().hosts_aceitos
        motivo = ""
        if _host(cab.get("host", "")) not in aceitos:
            motivo = (
                "Endereço não autorizado. Use http://localhost, ou acrescente este nome em VERUM_HOSTS."
            )
        # sem comparar http com https: atrás de um proxy, só ele sabe qual dos dois a pessoa usou
        elif "origin" in cab and cab["origin"].split("://", 1)[-1] != cab.get("host", ""):
            motivo = "Pedido vindo de outro site."
        elif scope["path"].startswith("/api") and cab.get("sec-fetch-site") in ("cross-site", "same-site"):
            motivo = "Pedido vindo de outro site."
        if motivo:
            return await JSONResponse({"detail": motivo}, 403)(scope, receive, send)

        async def enviar(m) -> None:
            if m["type"] == "http.response.start":
                m["headers"] = [
                    *m["headers"],
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"cross-origin-resource-policy", b"same-origin"),
                ]
                if not scope["path"].startswith("/api/docs"):
                    m["headers"].append((
                        b"content-security-policy",
                        b"default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                        b"object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
                    ))
            await send(m)

        return await self.app(scope, receive, enviar)


def criar_app() -> FastAPI:
    app = FastAPI(
        title="Verum Local", version=__version__, lifespan=_vida, docs_url="/api/docs", redoc_url=None,
        openapi_url="/api/openapi.json",
        description="API local do Verum. Não há login: ela só atende esta máquina.",
    )
    for rotas in (sistema.rotas, temas.rotas, documentos.rotas, extracoes.rotas, analise.rotas):
        app.include_router(rotas, prefix="/api")

    @app.exception_handler(RequestValidationError)
    async def invalido(_: Request, e: RequestValidationError) -> JSONResponse:
        partes = [
            f"{'.'.join(str(x) for x in erro['loc'][1:]) or 'corpo'}: {erro['msg']}" for erro in e.errors()
        ]
        return JSONResponse({"detail": "Pedido inválido. " + "; ".join(partes[:5])}, 422)

    @app.exception_handler(armazenamento.ArquivoRecusado)
    async def recusado(_: Request, e: armazenamento.ArquivoRecusado) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, 507)

    @app.api_route("/api/{resto:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    async def sem_rota(resto: str) -> JSONResponse:
        return JSONResponse({"detail": f"/api/{resto} não existe. Veja /api/docs."}, 404)

    @app.get("/{caminho:path}", include_in_schema=False)
    async def tela(caminho: str):
        base = config().interface.resolve()
        arquivo = (base / caminho).resolve()
        if caminho and arquivo.is_file() and base in arquivo.parents:
            fixo = "/assets/" in f"/{caminho}"
            return FileResponse(
                arquivo, headers={"Cache-Control": "public, max-age=31536000, immutable" if fixo else "no-cache"}
            )
        if (base / "index.html").exists():
            return FileResponse(base / "index.html", headers={"Cache-Control": "no-cache"})
        return HTMLResponse("<p>A interface não foi construída. A API está em <a href='/api/docs'>/api/docs</a>.</p>")

    app.add_middleware(SoDaqui)
    return app
