"""A maior preocupação do projeto: nada que a pessoa fez pode sumir."""

import io
import json
import sqlite3
import zipfile

import pytest
from conftest import EXEMPLOS, esperar

from verum import armazenamento, banco, copias
from verum.app import PastaEmUso
from verum.config import config

PDF = EXEMPLOS / "processo-ficticio-01.pdf"


def _primeiro(api, tema):
    return api.get("/api/documentos", params={"tema_id": tema}).json()["itens"][0]


def test_desligar_e_ligar_mantem_tudo(ligar):
    with ligar() as api:
        tema = api.post("/api/exemplos").json()["tema_id"]
        api.post("/api/lotes", json={"tema_id": tema})
        esperar(api)
        doc = _primeiro(api, tema)
        e = doc["extracao"]["id"]
        api.put(f"/api/extracoes/{e}/avaliacoes", json=[
            {"caminho": "processo.comarca", "resultado": "incorreto", "valor_corrigido": "Outra"}])
        antes = api.get(f"/api/documentos/{doc['id']}/revisao").json()
    with ligar() as api:
        assert api.get(f"/api/documentos/{doc['id']}/revisao").json() == antes
        assert api.get(f"/api/documentos/{doc['id']}/pdf").content.startswith(b"%PDF-")


def test_trabalho_interrompido_volta_para_a_fila(ligar):
    with ligar() as api:
        tema = api.post("/api/exemplos").json()["tema_id"]
        esperar(api)
        api.post("/api/lotes", json={"tema_id": tema})
        esperar(api)
    # como se a luz tivesse caído no meio
    con = sqlite3.connect(banco.caminho())
    con.execute("DELETE FROM extracoes")
    con.execute("UPDATE tarefas SET estado='rodando' WHERE tipo='extracao'")
    con.commit()
    con.close()
    with ligar() as api:
        esperar(api)
        assert api.get("/api/lotes").json()[0]["feita"] == 5
        assert _primeiro(api, tema)["situacao"] == "extraido"


def test_duas_instancias_na_mesma_pasta(ligar):
    with ligar(), pytest.raises(PastaEmUso), ligar():
        pass


def test_copia_completa_e_restauracao(com_exemplos):
    api, tema = com_exemplos
    api.put("/api/chaves/openai", json={"chave": "sk-segredo-que-nao-pode-vazar"})
    r = api.get("/api/armazenamento/copia.zip")
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert z.testzip() is None
    nomes = z.namelist()
    assert "verum.db" in nomes and sum(n.endswith(".pdf") for n in nomes) == 5
    assert not any(b"segredo-que-nao-pode-vazar" in z.read(n) for n in nomes), "a chave não vai na cópia"

    doc = _primeiro(api, tema)
    api.delete(f"/api/temas/{tema}")
    assert api.get("/api/temas").json() == []
    volta = api.post("/api/armazenamento/restaurar", files={"arquivo": ("c.zip", r.content)})
    assert volta.status_code == 200, volta.text
    assert volta.json()["documentos"] == 5
    assert (config().dados / volta.json()["guardado_em"] / "verum.db").exists(), "o que havia ficou guardado"
    assert _primeiro(api, tema) == doc
    assert api.get(f"/api/documentos/{doc['id']}/pdf").status_code == 200
    # e continua funcionando depois da troca
    api.post("/api/lotes", json={"tema_id": tema, "documentos": "todos"})
    esperar(api)
    assert api.get("/api/lotes").json()[0]["feita"] == 5


def _refazer(conteudo: bytes, mudar) -> bytes:
    z = zipfile.ZipFile(io.BytesIO(conteudo))
    arquivos = {n: z.read(n) for n in z.namelist()}
    mudar(arquivos)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as novo:
        for n, b in arquivos.items():
            novo.writestr(n, b)
    return buf.getvalue()


def _estragar_banco(a):
    a["verum.db"] = a["verum.db"][:5000]


def _faltar_arquivo(a):
    del a[next(n for n in a if n.endswith(".pdf"))]


def _fugir_da_pasta(a):
    import hashlib

    m = json.loads(a["manifesto.json"])
    a["documentos/../../fora.txt"] = b"x"
    m["sha256"]["documentos/../../fora.txt"] = hashlib.sha256(b"x").hexdigest()
    a["manifesto.json"] = json.dumps(m).encode()


def _do_futuro(a):
    a["manifesto.json"] = json.dumps(json.loads(a["manifesto.json"]) | {"formato": 99}).encode()


@pytest.mark.parametrize("mudar", [_estragar_banco, _faltar_arquivo, _fugir_da_pasta, _do_futuro])
def test_copia_ruim_nao_toca_nos_dados(com_exemplos, mudar):
    api, tema = com_exemplos
    ruim = _refazer(api.get("/api/armazenamento/copia.zip").content, mudar)
    antes = api.get("/api/documentos", params={"tema_id": tema}).json()
    r = api.post("/api/armazenamento/restaurar", files={"arquivo": ("c.zip", ruim)})
    assert r.status_code == 422, r.text
    assert api.get("/api/documentos", params={"tema_id": tema}).json() == antes
    assert not list(config().dados.parent.rglob("fora.txt"))
    assert not list(armazenamento.pasta("copias").glob(".*")), "não sobra lixo"


def test_banco_corrompido_volta_da_ultima_copia(ligar):
    with ligar() as api:
        api.post("/api/temas", json={"nome": "Antes"})
        api.post("/api/armazenamento/copias")
    banco.caminho().write_bytes(b"isto nao e um banco" * 1000)
    with ligar() as api:
        assert [t["nome"] for t in api.get("/api/temas").json()] == ["Antes"]
        assert "corrompido" in api.get("/api/configuracoes").json()["aviso"]
    assert list(config().dados.glob("verum-corrompido-*.db")), "o arquivo ruim não é apagado"


def test_excluir_vai_para_a_lixeira_e_volta_com_a_copia(com_exemplos):
    api, tema = com_exemplos
    nome = api.post("/api/armazenamento/copias").json()["nome"]
    doc = _primeiro(api, tema)
    assert api.delete(f"/api/documentos/{doc['id']}").status_code == 204
    assert (armazenamento.pasta("lixeira") / doc["id"]).exists()
    assert api.get(f"/api/documentos/{doc['id']}").status_code == 404
    r = api.post(f"/api/armazenamento/copias/{nome}/restaurar")
    assert r.json()["recuperados"] == [doc["id"]]
    assert api.get(f"/api/documentos/{doc['id']}/pdf").status_code == 200


def test_lixeira_so_esvazia_depois_do_prazo(pastas):
    import os
    import time

    armazenamento.preparar()
    for nome, dias in (("aaaaaaaaaaaa", 31), ("bbbbbbbbbbbb", 29)):
        p = armazenamento.pasta("lixeira") / nome
        p.mkdir()
        os.utime(p, (time.time() - dias * 86400,) * 2)
    armazenamento.esvaziar_lixeira()
    assert [p.name for p in armazenamento.pasta("lixeira").iterdir()] == ["bbbbbbbbbbbb"]


def test_copias_automaticas_nao_crescem_sem_fim(api, monkeypatch):
    marcas = (f"2026-01-{d:02d}-000000" for d in range(1, 29))
    monkeypatch.setattr(copias, "_marca", lambda: next(marcas))
    primeira = copias.fazer("manual").name
    for _ in range(20):
        copias.fazer()
    nomes = [c["nome"] for c in copias.listar()]
    assert primeira in nomes, "a que a pessoa pediu não é reciclada"
    assert sum("diaria" in n for n in nomes) == config().copias_automaticas


def test_dados_de_versao_mais_nova_nao_sao_tocados(ligar):
    with ligar():
        pass
    con = sqlite3.connect(banco.caminho())
    con.execute("UPDATE alembic_version SET version_num='9999'")
    con.commit()
    con.close()
    antes = banco.caminho().read_bytes()
    with pytest.raises(RuntimeError, match="mais nova"), ligar():
        pass
    assert banco.caminho().read_bytes() == antes


def test_entrada(api):
    tema = api.post("/api/temas", json={"nome": "T"}).json()["id"]
    entrada = armazenamento.pasta("entrada")
    (entrada / "sub").mkdir()
    (entrada / "a.pdf").write_bytes(PDF.read_bytes())
    (entrada / "sub" / "b.PDF").write_bytes((EXEMPLOS / "processo-ficticio-02.pdf").read_bytes())
    (entrada / "falso.pdf").write_bytes(b"oi")
    r = {x["nome"]: x["resultado"] for x in api.post("/api/entrada/importar", json={"tema_id": tema}).json()}
    assert r == {"a.pdf": "incluido", "sub - b.PDF": "incluido", "falso.pdf": "recusado"}
    assert [p.name for p in armazenamento.pdfs_na_entrada()] == ["falso.pdf"]


def test_envio_recusa_o_que_nao_presta(api):
    tema = api.post("/api/temas", json={"nome": "T"}).json()["id"]

    def enviar(nome, conteudo):
        return api.post("/api/documentos", data={"tema_id": tema}, files={"arquivos": (nome, conteudo)}).json()[0]

    assert enviar("a.pdf", b"")["resultado"] == "recusado"
    assert "não é um PDF" in enviar("a.pdf", b"PK\x03\x04")["mensagem"]
    assert "danificado" in enviar("a.pdf", b"%PDF-1.4 lixo")["mensagem"]
    bom = enviar("../../../etc/a:b?.pdf", PDF.read_bytes())
    assert bom["resultado"] == "incluido" and bom["nome"] == "a_b_.pdf"
    assert enviar("outro.pdf", PDF.read_bytes())["resultado"] == "repetido"
    assert len(list(armazenamento.pasta("documentos").iterdir())) == 1, "recusado não deixa resto"


def test_diagnostico_acusa_pdf_que_sumiu(com_exemplos):
    api, tema = com_exemplos
    armazenamento.pdf(_primeiro(api, tema)["id"]).unlink()
    d = api.get("/api/diagnostico").json()
    assert d["estado"] == "erro"
    assert any("sem o PDF" in i["detalhe"] for i in d["itens"])
