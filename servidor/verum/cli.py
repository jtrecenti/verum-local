"""Linha de comando: liga o servidor e conversa com ele.

Fora ``servir``, todo comando fala com o servidor pela API, então vale para gente e
para agente: ``--json`` devolve só JSON na saída padrão, e o código de saída é 0
quando deu certo, 1 quando deu errado e 2 quando o uso está errado.
"""

from __future__ import annotations

import argparse
import getpass
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

from verum import __version__


class Falha(Exception):
    """``resultado`` é o que deu para fazer: sai na saída padrão mesmo com o código 1."""

    def __init__(self, mensagem: str, resultado: Any = None) -> None:
        super().__init__(mensagem)
        self.resultado = resultado


def _api(a: argparse.Namespace, metodo: str, rota: str, *, cru: bool = False, **k: Any) -> Any:
    import httpx

    try:
        r = httpx.request(metodo, f"{a.servidor.rstrip('/')}/api{rota}", timeout=600, **k)
    except httpx.HTTPError as e:
        raise Falha(f"O Verum não está respondendo em {a.servidor} ({type(e).__name__}). Ele está ligado?") from e
    em_json = "json" in r.headers.get("content-type", "")
    if r.is_error:
        raise Falha(r.json().get("detail", r.text) if em_json else f"erro {r.status_code}")
    if cru:
        return r
    if r.status_code == 204:
        return None
    return r.json() if em_json else r


def _tema(a: argparse.Namespace) -> dict:
    temas = _api(a, "GET", "/temas")
    if not a.tema and len(temas) == 1:
        return temas[0]
    for t in temas:
        if a.tema and (str(t["id"]) == a.tema or t["nome"].lower() == a.tema.lower()):
            return t
    nomes = ", ".join(f"{t['id']}={t['nome']}" for t in temas) or "nenhum"
    raise Falha(f"Informe --tema com o id ou o nome. Existem: {nomes}.")


def _servir(a: argparse.Namespace) -> None:
    import uvicorn

    from verum.app import criar_app
    from verum.config import config

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    for falador in ("httpx", "httpx2", "alembic", "google_genai"):
        logging.getLogger(falador).setLevel(logging.WARNING)
    c = config()
    # um processo só: a fila e a trava de escrita do banco moram na memória dele
    uvicorn.run(criar_app(), host=c.host, port=c.porta, log_level="warning", server_header=False,
                timeout_graceful_shutdown=5)


def _diagnostico(a: argparse.Namespace) -> Any:
    d = _api(a, "GET", "/diagnostico")
    if not a.json:
        for i in d["itens"]:
            print(f"[{i['estado']:^5}] {i['nome']}: {i['detalhe']}")
    ruins = [i["nome"] for i in d["itens"] if i["estado"] == "erro"]
    if ruins:
        raise Falha(f"Há problema em: {', '.join(ruins)}.", d if a.json else None)
    return d if a.json else None


def _temas(a: argparse.Namespace) -> Any:
    if a.criar:
        return _api(a, "POST", "/temas", json={"nome": a.criar, "modelo_pronto": a.modelo_pronto})
    return _api(a, "GET", "/temas")


def _dicionario(a: argparse.Namespace) -> Any:
    t = _tema(a)
    if a.gravar:
        esquema = json.loads(sys.stdin.read() if a.gravar == "-" else Path(a.gravar).read_text())
        return _api(a, "POST", f"/temas/{t['id']}/dicionarios", json={"esquema": esquema, "nota": a.nota})
    if not t["dicionario_ativo"]:
        raise Falha("Este tema ainda não tem dicionário.")
    return _api(a, "GET", f"/dicionarios/{t['dicionario_ativo']['id']}")["esquema"]


def _importar(a: argparse.Namespace) -> Any:
    t = _tema(a)
    if not a.arquivos:
        return _tudo_entrou(_api(a, "POST", "/entrada/importar", json={"tema_id": t["id"]}))
    saida = []
    for nome in a.arquivos:
        p = Path(nome)
        arquivos = sorted(x for x in p.rglob("*") if x.suffix.lower() == ".pdf") if p.is_dir() else [p]
        if not arquivos:
            raise Falha(f"Não há nenhum PDF em {p}.", saida)
        for arq in arquivos:
            if not arq.exists():
                raise Falha(f"Não achei {arq}. Dentro do Docker só existe o que está em /dados/entrada.")
            with arq.open("rb") as f:
                saida += _api(a, "POST", "/documentos", data={"tema_id": t["id"]},
                              files={"arquivos": (arq.name, f, "application/pdf")})
    return _tudo_entrou(saida)


def _tudo_entrou(saida: list[dict]) -> list[dict]:
    recusados = [x["nome"] for x in saida if x["resultado"] == "recusado"]
    if recusados:
        raise Falha(f"{len(recusados)} de {len(saida)} recusados: {', '.join(recusados)[:300]}.", saida)
    return saida


def _extrair(a: argparse.Namespace) -> Any:
    t = _tema(a)
    pedido = {"tema_id": t["id"], "documentos": a.documento or ("todos" if a.todos else "pendentes")}
    pedido |= {k: v for k, v in (("provedor", a.provedor), ("modelo", a.modelo), ("envio", a.envio)) if v}
    estimativa = _api(a, "POST", "/lotes/estimar", json=pedido)
    if a.estimar:
        return estimativa
    lote = _api(a, "POST", "/lotes", json=pedido)
    if a.esperar:
        _esperar(a)
        lote = _api(a, "GET", f"/lotes/{lote['id']}")
        if faltou := lote["erro"] + lote["cancelada"]:
            motivo = lote["interrompido"] or next((e["erro"] for e in lote["erros"]), "")
            raise Falha(f"{faltou} de {lote['total']} documentos não foram extraídos. {motivo}".strip(), lote)
        return lote
    return lote | {"estimativa": estimativa}


def _esperar(a: argparse.Namespace) -> Any:
    fim = time.monotonic() + a.limite
    while time.monotonic() < fim:
        fila = _api(a, "GET", "/fila")
        if fila["parada"]:
            if n := fila["documentos_com_erro"]:
                _avisar(f"{n} documento(s) com erro na leitura. Veja a tela Documentos.")
            return fila
        time.sleep(1)
    raise Falha(f"Ainda há trabalho na fila depois de {a.limite} segundos.")


def _avisar(texto: str) -> None:
    print(f"Aviso: {texto}", file=sys.stderr)


def _exportar(a: argparse.Namespace) -> Any:
    t = _tema(a)
    r = _api(a, "GET", f"/temas/{t['id']}/exportar", cru=True,
             params={"formato": a.formato, "so_revisados": a.so_revisados})
    conteudo = r.content
    n, fora = (int(r.headers[f"x-verum-{h}"]) for h in ("documentos", "de-outra-versao"))
    if fora:
        _avisar(f"{fora} documento(s) ficaram de fora: foram extraídos com outra versão do dicionário. "
                "Refaça com: extrair --todos")
    if a.saida == "-":
        sys.stdout.buffer.write(conteudo)
        return None
    Path(a.saida).write_bytes(conteudo)
    return {"arquivo": a.saida, "bytes": len(conteudo), "documentos": n, "de_outra_versao": fora}


def _chave(a: argparse.Namespace) -> Any:
    # nunca por argumento: ficaria no histórico do terminal e na lista de processos
    chave = getpass.getpass("Chave (não aparece ao digitar): ") if sys.stdin.isatty() else sys.stdin.read()
    r = _api(a, "PUT", f"/chaves/{a.provedor}", json={"chave": chave.strip(), "url": a.url})
    teste = _api(a, "POST", f"/chaves/{a.provedor}/testar")
    if not teste["ok"]:
        raise Falha(f"A chave foi guardada, mas o teste falhou: {teste['mensagem']}")
    return r | {"modelos": teste["modelos"]}


def _modelo(a: argparse.Namespace) -> Any:
    return _api(a, "PATCH", "/configuracoes", json={"provedor": a.provedor, "modelo": a.modelo})


def _copia(a: argparse.Namespace) -> Any:
    import httpx

    parcial = Path(f"{a.saida}.parcial")
    try:
        with httpx.stream("GET", f"{a.servidor.rstrip('/')}/api/armazenamento/copia.zip", timeout=600) as r:
            if r.is_error:
                raise Falha(f"erro {r.status_code}")
            with parcial.open("wb") as f:
                for bloco in r.iter_bytes():
                    f.write(bloco)
    except httpx.HTTPError as e:
        parcial.unlink(missing_ok=True)  # uma cópia pela metade passaria por boa
        raise Falha(f"A cópia não terminou ({type(e).__name__}). O Verum está ligado em {a.servidor}?") from e
    parcial.replace(a.saida)
    return {"arquivo": a.saida, "bytes": Path(a.saida).stat().st_size}


def _restaurar(a: argparse.Namespace) -> Any:
    if not a.sim:
        raise Falha("Restaurar troca todos os dados atuais pelos da cópia. Repita com --sim para confirmar.")
    with open(a.arquivo, "rb") as f:
        return _api(a, "POST", "/armazenamento/restaurar", files={"arquivo": f})


def _mostrar(x: Any, em_json: bool) -> None:
    if x is None:
        return
    if em_json or not isinstance(x, list) or not x or not isinstance(x[0], dict):
        print(json.dumps(x, ensure_ascii=False, indent=2))
        return
    for i in x:
        print("  ".join(f"{k}={v}" for k, v in i.items() if not isinstance(v, (dict, list)) and v not in ("", None)))


def _argumentos() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="verum", description="Verum AI")
    p.add_argument("--version", action="version", version=__version__)
    comum = argparse.ArgumentParser(add_help=False)
    comum.add_argument("--servidor", default=os.environ.get(
        "VERUM_SERVIDOR", f"http://127.0.0.1:{os.environ.get('VERUM_PORTA', '8321')}"))
    comum.add_argument("--json", action="store_true", help="saída em JSON")
    com_tema = argparse.ArgumentParser(add_help=False)
    com_tema.add_argument("--tema", help="id ou nome (dispensável se só houver um)")
    sub = p.add_subparsers(dest="comando", required=True, metavar="comando")

    def comando(nome: str, ajuda: str, fazer, tema: bool = False) -> argparse.ArgumentParser:
        c = sub.add_parser(nome, help=ajuda, description=ajuda, parents=[comum, com_tema] if tema else [comum])
        c.set_defaults(fazer=fazer)
        return c

    comando("servir", "liga o servidor", _servir)
    comando("diagnostico", "confere armazenamento, banco, OCR e chave", _diagnostico)
    c = comando("temas", "lista ou cria temas", _temas)
    c.add_argument("--criar", metavar="NOME")
    c.add_argument("--modelo-pronto", choices=["homicidio", "decisao"])
    c = comando("dicionario", "mostra o dicionário ativo ou grava uma versão nova", _dicionario, True)
    c.add_argument("--gravar", metavar="ARQUIVO", help="JSON Schema; - lê da entrada padrão")
    c.add_argument("--nota", default="", help="o que mudou nesta versão")
    c = comando("importar", "inclui PDFs (sem arquivos: os da pasta entrada)", _importar, True)
    c.add_argument("arquivos", nargs="*")
    c = comando("extrair", "extrai os dados com o modelo escolhido", _extrair, True)
    c.add_argument("--documento", action="append", metavar="ID")
    c.add_argument("--todos", action="store_true", help="refaz também os já extraídos")
    c.add_argument("--provedor")
    c.add_argument("--modelo")
    c.add_argument("--envio", choices=["texto", "digitalizados", "original"],
                   help="o que o modelo recebe: o texto (com OCR), o PDF só dos digitalizados, ou o PDF de todos")
    c.add_argument("--estimar", action="store_true", help="só mostra o custo previsto")
    c.add_argument("--esperar", action="store_true", help="só volta quando terminar")
    c.add_argument("--limite", type=int, default=3600, help="segundos de espera")
    c = comando("esperar", "espera a fila esvaziar", _esperar)
    c.add_argument("--limite", type=int, default=3600)
    c = comando("exportar", "grava os dados num arquivo", _exportar, True)
    c.add_argument("--formato", choices=["xlsx", "csv", "json"], default="xlsx")
    c.add_argument("--saida", required=True, help="- escreve na saída padrão")
    c.add_argument("--so-revisados", action="store_true")
    c = comando("chave", "guarda uma chave de API, lida da entrada padrão", _chave)
    c.add_argument("provedor", choices=["openai", "anthropic", "gemini", "compativel"])
    c.add_argument("--url", default="", help="só para servidor compatível")
    c = comando("modelo", "escolhe o modelo padrão", _modelo)
    c.add_argument("provedor", choices=["openai", "anthropic", "gemini", "compativel", "demo"])
    c.add_argument("modelo")
    c = comando("copia", "baixa uma cópia de segurança completa", _copia)
    c.add_argument("saida")
    c = comando("restaurar", "troca tudo pelo conteúdo de uma cópia", _restaurar)
    c.add_argument("arquivo")
    c.add_argument("--sim", action="store_true", help="confirma a troca")
    comando("exemplos", "carrega documentos fictícios", lambda a: _api(a, "POST", "/exemplos"))
    return p


def principal() -> None:
    a = _argumentos().parse_args()
    try:
        _mostrar(a.fazer(a), a.json)
    except (Falha, OSError, ValueError) as e:
        _mostrar(getattr(e, "resultado", None), a.json)
        print(json.dumps({"erro": str(e)}, ensure_ascii=False) if a.json else f"Erro: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    principal()
