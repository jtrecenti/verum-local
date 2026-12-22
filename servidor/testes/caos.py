"""Mata o servidor em momentos sorteados e confere que nada confirmado se perdeu.

    uv run python testes/caos.py --voltas 60 --semente 1

Não roda com a suíte: demora, e o acaso não combina com integração contínua. A pessoa
é imitada por operações sorteadas; o que o servidor respondeu "feito" tem de estar lá
depois do kill -9. O que estava no ar quando ele morreu pode ter acontecido ou não, mas
por inteiro.
"""

import argparse
import copy
import hashlib
import os
import random
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx

EXEMPLOS = Path(__file__).parent.parent / "verum" / "exemplos"
PDF = (EXEMPLOS / "processo-ficticio-01.pdf").read_bytes()
PORTA = 8377
ESQUEMA = {"type": "object", "properties": {"processo": {"type": "object", "properties": {
    "comarca": {"type": "string"}, "tipo_crime": {"type": "string"}}}}}


class Servidor:
    def __init__(self, pasta: Path):
        self.env = os.environ | {"VERUM_DADOS": str(pasta / "dados"), "VERUM_SEGREDOS": str(pasta / "segredos"),
                                 "VERUM_PORTA": str(PORTA)}
        self.log = (pasta / "servidor.log").open("ab")

    def ligar(self):
        self.p = subprocess.Popen([str(Path(sys.executable).parent / "verum"), "servir"], env=self.env,
                                  stdout=self.log, stderr=self.log)
        self.http = httpx.Client(base_url=f"http://localhost:{PORTA}/api", timeout=30)
        for _ in range(300):
            try:
                if self.http.get("/saude").status_code == 200:
                    return
            except httpx.HTTPError:
                assert self.p.poll() is None, f"não ligou: {Path(self.log.name).read_text()[-1500:]}"
                time.sleep(0.05)
        raise AssertionError("o servidor demorou demais")

    def matar(self):
        self.p.send_signal(signal.SIGKILL)
        self.p.wait()


class Pessoa:
    """Faz coisas e anota o que o servidor confirmou: ``docs[id] = (sha do PDF, avaliação)``."""

    def __init__(self, sorte: random.Random):
        self.sorte, self.docs, self.n = sorte, {}, 0
        self.copias: dict[str, dict] = {}
        self.diario: list[str] = []
        self.zips: list[tuple[bytes, dict]] = []
        self.possiveis: list[dict] = []
        """Estados aceitáveis se o servidor morrer durante a operação em curso."""

    def preparar(self, h):
        self.tema = h.post("/temas", json={"nome": "Caos"}).json()["id"]
        h.post(f"/temas/{self.tema}/dicionarios", json={"esquema": ESQUEMA}).raise_for_status()

    def agir(self, h):
        self.diario.append(qual := self.sorte.choices(
            ["enviar", "avaliar", "extrair", "excluir", "copiar", "baixar", "voltar", "restaurar"],
            [8, 8, 4, 2, 2, 1, 2, 2])[0])
        getattr(self, qual)(h)

    def _talvez(self, *outros):
        self.possiveis = [copy.deepcopy(self.docs), *map(copy.deepcopy, outros)]

    def enviar(self, h):
        self.n += 1
        pdf = PDF + f"\n%{self.n}-{self.sorte.random()}\n".encode()
        self._talvez()
        self.novo = hashlib.sha256(pdf).hexdigest()  # pode ter entrado sem a resposta chegar
        r = h.post("/documentos", data={"tema_id": self.tema}, files={"arquivos": (f"d{self.n}.pdf", pdf)})
        self.docs[r.json()[0]["id"]] = (self.novo, None)

    def extrair(self, h):
        self._talvez()
        h.post("/lotes", json={"tema_id": self.tema, "provedor": "demo", "modelo": "demonstracao"})

    def avaliar(self, h):
        if not self.docs:
            return
        id_ = self.sorte.choice(list(self.docs))
        r = h.get(f"/documentos/{id_}/revisao")
        if r.status_code != 200:
            return
        texto = f"valor {self.sorte.randrange(10**6)}"
        depois = self.docs | {id_: (self.docs[id_][0], texto)}
        self._talvez(depois)
        r = h.put(f"/extracoes/{r.json()['extracao']['id']}/avaliacoes", json=[
            {"caminho": "processo.comarca", "resultado": "incorreto", "valor_corrigido": texto}])
        if r.status_code == 200:
            self.docs = depois

    def excluir(self, h):
        if len(self.docs) < 3:
            return
        id_ = self.sorte.choice(list(self.docs))
        depois = {k: v for k, v in self.docs.items() if k != id_}
        self._talvez(depois)
        certo(h.delete(f"/documentos/{id_}"))
        self.docs = depois

    def copiar(self, h):
        self._talvez()
        self.copias[h.post("/armazenamento/copias").json()["nome"]] = copy.deepcopy(self.docs)

    def baixar(self, h):
        self._talvez()
        r = h.get("/armazenamento/copia.zip")
        self.zips = [*self.zips[-2:], (r.content, copy.deepcopy(self.docs))]

    def voltar(self, h):
        existentes = {c["nome"] for c in h.get("/armazenamento").json()["copias_automaticas"]}
        if nomes := sorted(existentes & set(self.copias)):
            nome = self.sorte.choice(nomes)
            self._talvez(self.copias[nome])
            certo(h.post(f"/armazenamento/copias/{nome}/restaurar"))
            self.docs = copy.deepcopy(self.copias[nome])

    def restaurar(self, h):
        if self.zips:
            zipado, estado = self.sorte.choice(self.zips)
            self._talvez(estado)
            certo(h.post("/armazenamento/restaurar", files={"arquivo": ("c.zip", zipado)}))
            self.docs = copy.deepcopy(estado)


def certo(r: httpx.Response) -> httpx.Response:
    assert r.status_code < 400, f"{r.request.method} {r.request.url.path}: {r.status_code} {r.text[:600]}"
    return r


def estado_real(h, pasta: Path, tema: int) -> dict:
    saida = {}
    for d in h.get("/documentos", params={"tema_id": tema, "por_pagina": 1000}).json()["itens"]:
        pdfs = list((pasta / "dados/documentos" / d["id"]).glob("*.pdf"))
        assert len(pdfs) == 1, f"o documento {d['id']} está sem PDF"
        valor = None
        if d["extracao"]:
            v = h.get(f"/documentos/{d['id']}/revisao").json()["variaveis"]
            a = next(x for x in v if x["caminho"] == "processo.comarca")["avaliacao"]
            valor = a and a["valor_corrigido"]
        saida[d["id"]] = (hashlib.sha256(pdfs[0].read_bytes()).hexdigest(), valor)
    return saida


def conferir(h, pasta: Path, pessoa: Pessoa) -> None:
    aviso = h.get("/configuracoes").json()["aviso"]
    assert "corrompido" not in aviso and "não estava" not in aviso, aviso
    real = estado_real(h, pasta, pessoa.tema)
    esperados = pessoa.possiveis or [pessoa.docs]
    sem_novo = {k: v for k, v in real.items() if v[0] != getattr(pessoa, "novo", "")}
    if real not in esperados and sem_novo not in esperados:
        for e in esperados:
            print("  sumiu:", {k: v for k, v in e.items() if real.get(k) != v}, "sobrou:", set(real) - set(e))
        raise AssertionError("o que o servidor confirmou não está lá")
    pessoa.docs, pessoa.possiveis = real, []
    con = sqlite3.connect(f"file:{pasta}/dados/verum.db?mode=ro", uri=True)
    assert con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert not con.execute("PRAGMA foreign_key_check").fetchall()
    con.close()


def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--voltas", type=int, default=60)
    a.add_argument("--semente", type=int, default=1)
    a = a.parse_args()
    sorte = random.Random(a.semente)
    with tempfile.TemporaryDirectory() as tmp:
        pasta, pessoa, conta = Path(tmp), Pessoa(sorte), {}
        servidor = Servidor(pasta)
        servidor.ligar()
        pessoa.preparar(servidor.http)
        for volta in range(a.voltas):
            relogio = threading.Timer(sorte.uniform(0.05, 1.6), servidor.matar)
            relogio.start()
            try:
                while True:
                    pessoa.agir(servidor.http)
                    pessoa.possiveis = []
            except httpx.TransportError:
                pass
            relogio.join()
            nome = "no meio de algo" if pessoa.possiveis else "entre operações"
            conta[nome] = conta.get(nome, 0) + 1
            servidor.ligar()
            try:
                conferir(servidor.http, pasta, pessoa)
            except AssertionError:
                print(f"FALHOU na volta {volta}, semente {a.semente}")
                print("últimas operações:", pessoa.diario[-12:])
                for p in sorted((pasta / "dados").glob("*/*")):
                    print("  ", p.relative_to(pasta), sorted(x.name for x in p.iterdir()) if p.is_dir() else "")
                print((pasta / "servidor.log").read_text()[-2000:])
                servidor.matar()
                raise
        servidor.matar()
        print(f"{a.voltas} mortes ({conta}), {len(pessoa.docs)} documentos no fim, nada confirmado se perdeu")


if __name__ == "__main__":
    main()
