"""Defeitos achados na segunda revisão independente. Cada teste reproduz o caso relatado."""

import io
import json
import shutil
import sqlite3
import threading
from pathlib import Path

import pytest
from conftest import esperar
from sqlalchemy import func, select
from test_fluxo import _docs, com_falso  # noqa: F401  (é uma fixture)

from verum import armazenamento, banco, copias, extrair, provedores
from verum.config import config
from verum.modelos import Documento, Extracao, Gasto
from verum.nucleo.numeros import ler_numero

BOA = {"a": {"x": "ok"}, "b": {"n": 1}}


def _com_trabalho(ligar):
    with ligar() as api:
        api.post("/api/temas", json={"nome": "Meu trabalho"})
        copias.fazer("manual")


def _estragar():
    p = banco.caminho()
    p.write_bytes(b"x" * 100 + p.read_bytes()[100:])


def _confere_que_voltou(ligar, trecho):
    with ligar() as api:
        assert [t["nome"] for t in api.get("/api/temas").json()] == ["Meu trabalho"]
        assert trecho in api.get("/api/configuracoes").json()["aviso"]


def test_disco_cheio_ao_socorrer_o_banco_nao_recomeca_vazio(ligar, monkeypatch):
    _com_trabalho(ligar)
    _estragar()

    def cheio(*_):
        raise sqlite3.OperationalError("database or disk is full")

    with monkeypatch.context() as m:
        m.setattr(banco, "copiar", cheio)
        with pytest.raises(sqlite3.OperationalError), ligar():
            pass
    _confere_que_voltou(ligar, "corrompido")  # o Docker religa sozinho


@pytest.mark.parametrize("estrago", [lambda p: p.unlink(), lambda p: p.write_bytes(b"")])
def test_banco_sumido_ou_zerado_volta_da_copia(ligar, estrago):
    _com_trabalho(ligar)
    estrago(banco.caminho())
    banco.caminho().with_name("verum.db-journal").write_bytes(b"resto de outro banco")
    _confere_que_voltou(ligar, "não estava na pasta")


def test_disco_cheio_nao_e_banco_com_defeito(api, monkeypatch):
    de_verdade = sqlite3.connect

    class Cheio(sqlite3.Connection):
        def backup(self, *a, **k):
            raise sqlite3.OperationalError("database or disk is full")

    with monkeypatch.context() as m:
        m.setattr(banco.sqlite3, "connect", lambda *a, **k: de_verdade(*a, **k, factory=Cheio))
        r = api.post("/api/armazenamento/copias")
    assert r.status_code == 507 and "espaço" in r.json()["detail"]
    assert not copias.problema
    assert not [p for p in armazenamento.pasta("copias").iterdir() if "conferindo" in p.name]


def test_restauracao_que_falha_nao_perde_a_extracao_ja_paga(com_falso, monkeypatch):  # noqa: F811
    api, tema, _ = com_falso
    copia = api.get("/api/armazenamento/copia.zip").content
    dentro, solta = threading.Event(), threading.Event()

    def lento(*_):
        dentro.set()
        solta.wait(20)
        return provedores.Resposta(BOA, 1000, 100)

    monkeypatch.setattr(provedores, "chamar", lento)
    doc = _docs(api, tema)["itens"][0]["id"]
    api.post("/api/lotes", json={"tema_id": tema, "documentos": [doc]})
    assert dentro.wait(10)
    trocar = Path.replace

    def em_uso(self, alvo):
        if self.name == "documentos" and self.parent == config().dados:
            raise PermissionError("em uso")
        return trocar(self, alvo)

    with monkeypatch.context() as m:
        m.setattr(Path, "replace", em_uso)
        r = api.post("/api/armazenamento/restaurar", files={"arquivo": ("c.zip", io.BytesIO(copia))})
    assert r.status_code == 507 and "nada mudou" in r.json()["detail"]
    solta.set()
    esperar(api)
    with banco.ler() as s:
        assert s.scalar(select(func.count()).select_from(Gasto)) == 1
        assert s.scalar(select(func.count()).select_from(Extracao)) == 1


@pytest.mark.parametrize("devolver", [True, False])
def test_documento_sem_texto_nao_e_enviado_vazio(com_falso, devolver):  # noqa: F811
    api, tema, falso = com_falso
    falso.respostas.append(BOA)
    d = _docs(api, tema)["itens"][0]
    pasta = config().dados / "documentos" / d["id"]
    pdf = next(pasta.glob("*.pdf")).read_bytes()
    shutil.rmtree(pasta)
    if devolver:
        api.post("/api/documentos", data={"tema_id": tema}, files={"arquivos": ("x.pdf", pdf)})
    api.post("/api/lotes", json={"tema_id": tema, "documentos": [d["id"]]})
    esperar(api)
    agora = next(x for x in _docs(api, tema)["itens"] if x["id"] == d["id"])
    if devolver:
        assert agora["situacao"] == "extraido" and "Serra Clara" in str(falso.pedidos[-1]["corpo"])
    else:
        assert agora["situacao"] == "erro" and "Envie o arquivo de novo" in agora["erro"]
        assert not falso.pedidos, "nada foi cobrado"


def test_texto_apagado_e_lido_de_novo_antes_de_extrair(com_falso):  # noqa: F811
    api, tema, falso = com_falso
    falso.respostas.append(BOA)
    d = _docs(api, tema)["itens"][0]
    (config().dados / "documentos" / d["id"] / "texto.txt").unlink()
    api.post("/api/lotes", json={"tema_id": tema, "documentos": [d["id"]]})
    esperar(api)
    assert len(falso.pedidos) == 1 and "Serra" in str(falso.pedidos[0]["corpo"])


def test_avaliar_extracao_substituida_e_recusado(com_exemplos):
    api, tema = com_exemplos
    d = _docs(api, tema)["itens"][0]
    api.post("/api/lotes", json={"tema_id": tema, "documentos": [d["id"]]})
    esperar(api)
    velha = d["extracao"]["id"]
    r = api.put(f"/api/extracoes/{velha}/avaliacoes", json=[{"caminho": "processo.comarca", "resultado": "correto"}])
    assert r.status_code == 409 and "extraído de novo" in r.json()["detail"]
    assert api.post(f"/api/extracoes/{velha}/aprovar-restantes").status_code == 409


def test_queda_antes_de_trazer_os_pdfs_da_lixeira(ligar, monkeypatch):
    class Queda(BaseException):
        pass

    def cai(_):
        raise Queda

    with ligar() as api:
        tema = api.post("/api/exemplos").json()["tema_id"]
        esperar(api)
        copia = copias.fazer("manual").name
        d = _docs(api, tema)["itens"][0]["id"]
        api.delete(f"/api/documentos/{d}")
        with monkeypatch.context() as m:
            m.setattr(armazenamento, "recuperar_da_lixeira", cai)
            with pytest.raises(Queda):
                copias.restaurar_banco(copia)
    with ligar():
        assert armazenamento.pdf(d) and not (config().dados / "lixeira" / d).exists()


def test_leitura_ja_paga_nao_e_paga_de_novo(monkeypatch):
    chamadas = []

    def chamar(_, pedido):
        chamadas.append(tuple(pedido.esquema["properties"]))
        if len(chamadas) in (2, 3):
            raise provedores.ErroDoProvedor("limite", "devagar")
        return provedores.Resposta({n: {} for n in chamadas[-1]}, 100_000, 100)

    monkeypatch.setattr(provedores, "chamar", chamar)
    bloco = {"type": "object", "properties": {f"c{j}": {"type": "string", "description": "x" * 300} for j in range(35)}}
    grande = {"type": "object", "properties": {"b0": bloco, "b1": bloco}}
    pagos, parcial = [], extrair.Parcial()
    for _ in range(3):
        try:
            r = extrair.extrair(grande, "texto", provedor="gemini", modelo="gemini-3.8-flash",
                                ao_pagar=lambda e, _: pagos.append(e), parcial=parcial)
        except provedores.ErroDoProvedor:
            continue
    assert chamadas == [("b0",), ("b1",), ("b1",), ("b1",)] and pagos == [100_000] * 2
    assert r.leituras == 2 and r.tokens_entrada == 200_000 and list(r.saida) == ["b0", "b1"]


@pytest.mark.parametrize(("texto", "numero"), [
    ("50 mil", 50_000), ("R$ 1,5 milhão", 1_500_000), ("R$ 2 mil reais", 2_000), ("1,1 milhões", 1_100_000),
    ("3 bilhões", 3_000_000_000), ("Idade - 34", 34), ("-5", -5), ("- 5", -5), ("R$ -5", -5), ("(-3)", -3),
    ("10 milhas", 10), ("2 mil e 500", None), ("R$ 1.234,56", 1234.56),
])
def test_numero_com_escala_e_com_traco(texto, numero):
    assert ler_numero(texto) == numero


def test_escala_vale_tambem_nas_regras(com_exemplos):
    api, tema = com_exemplos
    r = api.post(f"/api/temas/{tema}/regras/testar", json={
        "codigo": "def verificar(doc):\n    return str(numero('R$ 1,5 mil'))"}).json()
    assert json.dumps(r["achados"]).count('"1500"') == 5, r


def test_a_revisao_enxerga_todos_os_documentos(com_exemplos):
    """A lista de documentos vem em páginas de até mil; andar na revisão não pode parar aí."""
    api, tema = com_exemplos
    base = next(d for d in _docs(api, tema)["itens"])
    with banco.escrever() as s:
        original = s.get(Extracao, base["extracao"]["id"])
        for i in range(1100):
            s.add(Documento(id=f"{i:012x}", tema_id=tema, nome=f"a{i:04d}.pdf", sha256=f"{i:064x}",
                            tamanho=1, paginas=1, situacao_texto="pronto"))
            s.add(Extracao(documento_id=f"{i:012x}", dicionario_id=original.dicionario_id, provedor="demo",
                           modelo="demonstracao", saida=original.saida, total_variaveis=21))
    ordem = api.get(f"/api/temas/{tema}/revisao").json()
    assert len(ordem) == 1105 and ordem[0]["situacao"] == "extraido"


def test_voltar_a_copia_automatica_depois_de_restaurar_a_completa_traz_os_pdfs(com_exemplos):
    """Achado por testes/caos.py: os PDFs estavam em copias/antes-de-restaurar-… e ninguém olhava lá."""
    api, tema = com_exemplos
    antiga = api.get("/api/armazenamento/copia.zip").content
    pdf = (config().dados / "documentos" / _docs(api, tema)["itens"][0]["id"])
    novo = api.post("/api/documentos", data={"tema_id": tema}, files={
        "arquivos": ("novo.pdf", next(pdf.glob("*.pdf")).read_bytes() + b"\n%outro\n")}).json()[0]["id"]
    esperar(api)
    recente = api.post("/api/armazenamento/copias").json()["nome"]
    assert api.post("/api/armazenamento/restaurar", files={"arquivo": ("c.zip", antiga)}).status_code == 200
    assert armazenamento.pdf(novo) is None
    r = api.post(f"/api/armazenamento/copias/{recente}/restaurar").json()
    assert r["recuperados"] == [novo] and armazenamento.pdf(novo)
    assert len(list(config().dados.glob(f"copias/antes-de-restaurar-*/documentos/{novo}/*.pdf"))) == 1
