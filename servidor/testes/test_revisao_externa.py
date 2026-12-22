"""Defeitos achados numa revisão independente. Cada teste falhava antes do conserto."""

import json
import os
import signal
import sqlite3
import subprocess
import sys
import time

import pytest
from conftest import EXEMPLOS, esperar
from sqlalchemy.exc import OperationalError
from test_fluxo import _docs, com_falso  # noqa: F401  (é uma fixture)

from verum import banco, copias
from verum.config import config

BOA = {"a": {"x": "ok"}, "b": {"n": 1}}
CARO = {"precos": {"compativel:falso": {"entrada": 900, "saida": 900}}, "paralelismo": 1}


# --------------------------------------------------------------- queda de energia
def test_queda_no_meio_de_uma_gravacao_nao_e_corrupcao(ligar, pastas):
    with ligar() as api:
        for n in range(5):
            api.post("/api/temas", json={"nome": f"T{n}"})
    arquivo = banco.caminho()
    # outro processo morre com a transação aberta e o diário no disco
    p = subprocess.Popen([sys.executable, "-c", f"""
import sqlite3, time
c = sqlite3.connect({str(arquivo)!r}, isolation_level=None)
c.execute("PRAGMA journal_mode=TRUNCATE"); c.execute("PRAGMA cache_size=1")
c.execute("BEGIN IMMEDIATE")
c.execute("UPDATE temas SET descricao = hex(randomblob(200000))")
print("aberta", flush=True); time.sleep(60)"""], stdout=subprocess.PIPE, text=True)
    p.stdout.readline()
    os.kill(p.pid, signal.SIGKILL)
    p.wait()
    assert arquivo.with_name("verum.db-journal").stat().st_size > 0, "o teste precisa de um diário pendente"
    with ligar() as api:
        assert len(api.get("/api/temas").json()) == 5
        assert api.get("/api/configuracoes").json()["aviso"] == ""
    assert not list(config().dados.glob("verum-corrompido-*"))


def test_banco_trancado_por_outro_programa_nao_e_corrupcao(ligar, monkeypatch):
    with ligar() as api:
        api.post("/api/temas", json={"nome": "T"})
    de_verdade = sqlite3.connect
    monkeypatch.setattr(banco.sqlite3, "connect", lambda *a, **k: de_verdade(*a, **(k | {"timeout": 0.1})))
    outro = de_verdade(banco.caminho(), isolation_level=None)
    outro.execute("BEGIN EXCLUSIVE")
    with pytest.raises(banco.BancoInacessivel, match="Nada foi alterado"), ligar():
        pass
    outro.close()
    with ligar() as api:
        assert len(api.get("/api/temas").json()) == 1


@pytest.mark.parametrize("parar_em", range(1, 5))
def test_queda_no_meio_da_restauracao_volta_ao_que_era(ligar, monkeypatch, parar_em):
    from pathlib import Path

    with ligar() as api:
        api.post("/api/exemplos")
        esperar(api)
        copia = api.get("/api/armazenamento/copia.zip").content
        api.post("/api/temas", json={"nome": "Feito depois da cópia"})

        class Queda(BaseException):
            pass

        feitas, trocar = [0], Path.replace

        def replace(self, alvo):
            if banco.portao._fechado and not str(self).endswith(".parcial"):
                feitas[0] += 1
                if feitas[0] == parar_em:
                    raise Queda
            return trocar(self, alvo)

        monkeypatch.setattr(Path, "replace", replace)
        import io
        with pytest.raises(Queda):
            copias.restaurar_completa(io.BytesIO(copia))
        monkeypatch.undo()
        monkeypatch.setenv("VERUM_DADOS", str(config().dados))
    banco.esquecer_engine()
    with ligar() as api:
        assert "interrompida" in api.get("/api/configuracoes").json()["aviso"]
        assert {t["nome"] for t in api.get("/api/temas").json()} == {
            "Exemplo: homicídios fictícios", "Feito depois da cópia"}
        assert api.get("/api/diagnostico").json()["itens"][4]["estado"] == "ok", "todos com PDF"
    with ligar() as api:
        assert api.get("/api/configuracoes").json()["aviso"] == ""


def test_copia_de_banco_estragado_nao_expulsa_as_boas(com_exemplos, monkeypatch):
    api, _ = com_exemplos
    monkeypatch.setenv("VERUM_COPIAS_AUTOMATICAS", "1")
    boa = copias.fazer()
    monkeypatch.setattr(copias.banco, "integro", lambda _: "page 7 is never used")
    with pytest.raises(copias.BancoComDefeito):
        copias.fazer()
    assert [c["nome"] for c in copias.listar() if c["motivo"] == "diaria"][0] == boa.name
    assert "defeito" in api.get("/api/configuracoes").json()["aviso"]
    monkeypatch.undo()
    copias.problema = ""


# ------------------------------------------------------------------------ dinheiro
def test_resposta_ruim_tambem_conta_no_teto(com_falso):  # noqa: F811
    api, tema, falso = com_falso
    api.patch("/api/configuracoes", json=CARO | {"teto_mensal_usd": 1})
    falso.respostas.append("isto não é json")
    api.post("/api/lotes", json={"tema_id": tema})
    fim = time.monotonic() + 40
    while not api.get("/api/fila").json()["parada"] and time.monotonic() < fim:
        time.sleep(0.1)
    assert len(falso.pedidos) <= 3, "duas tentativas no máximo por documento, e o teto para o resto"
    assert api.get("/api/configuracoes").json()["gasto_do_mes_usd"] >= 1
    assert "teto" in api.get("/api/lotes").json()[0]["interrompido"]


def test_excluir_nao_devolve_o_dinheiro_e_o_assistente_obedece_ao_teto(com_falso):  # noqa: F811
    api, tema, falso = com_falso
    api.patch("/api/configuracoes", json=CARO | {"teto_mensal_usd": 1000})
    falso.respostas.append(BOA)
    api.post("/api/lotes", json={"tema_id": tema})
    esperar(api)
    gasto = api.get("/api/configuracoes").json()["gasto_do_mes_usd"]
    assert gasto > 0
    falso.respostas[:] = [{"blocos": [{"nome": "a", "instrucao": "", "repete": False, "campos": [
        {"nome": "b", "instrucao": "", "tipo": "texto", "categorias": []}]}]}]
    assert api.post("/api/dicionarios/gerar", json={"objetivo": "saber quem ganhou"}).status_code == 200
    depois = api.get("/api/configuracoes").json()["gasto_do_mes_usd"]
    assert depois > gasto
    copia = api.post("/api/armazenamento/copias").json()["nome"]
    api.post("/api/dicionarios/gerar", json={"objetivo": "saber quem ganhou"})
    agora = api.get("/api/configuracoes").json()["gasto_do_mes_usd"]
    api.post(f"/api/armazenamento/copias/{copia}/restaurar")
    assert api.get("/api/configuracoes").json()["gasto_do_mes_usd"] == pytest.approx(agora), "voltar no tempo não zera"
    for d in _docs(api, tema)["itens"]:
        api.delete(f"/api/documentos/{d['id']}")
    assert api.get("/api/configuracoes").json()["gasto_do_mes_usd"] == pytest.approx(agora)
    api.patch("/api/configuracoes", json={"teto_mensal_usd": 0.01})
    r = api.post("/api/dicionarios/gerar", json={"objetivo": "saber quem ganhou"})
    assert r.status_code == 409 and "teto" in r.json()["detail"]


def test_restaurar_nao_recomeca_a_gastar_sozinho(com_falso):  # noqa: F811
    api, tema, falso = com_falso
    api.patch("/api/configuracoes", json={"paralelismo": 1})
    falso.respostas.append((503, "fora do ar"))
    api.post("/api/lotes", json={"tema_id": tema})
    fim = time.monotonic() + 20
    while not api.get("/api/lotes").json()[0]["aguardando"] and time.monotonic() < fim:
        time.sleep(0.05)
    copia = api.post("/api/armazenamento/copias").json()["nome"]
    api.post(f"/api/lotes/{api.get('/api/lotes').json()[0]['id']}/cancelar")
    esperar(api)
    antes = len(falso.pedidos)
    falso.respostas[:] = [BOA]
    api.post(f"/api/armazenamento/copias/{copia}/restaurar")
    time.sleep(3)
    assert len(falso.pedidos) == antes
    lote = api.get("/api/lotes").json()[0]
    assert lote["cancelada"] == 3 and "restaurar" in lote["interrompido"]
    assert api.post("/api/lotes", json={"tema_id": tema}).json()["documentos"] == 3


def test_cancelado_com_chamada_no_ar_nao_volta_ao_ligar(ligar, pastas):
    from verum.modelos import Tarefa

    with ligar() as api:
        tema = api.post("/api/exemplos").json()["tema_id"]
        esperar(api)
        api.post("/api/lotes", json={"tema_id": tema, "provedor": "demo", "modelo": "demonstracao"})
        esperar(api)
    with banco.escrever() as s:
        t = s.query(Tarefa).filter(Tarefa.tipo == "extracao").first()
        t.estado, t.lote.interrompido = "rodando", "Cancelado por você."
    with ligar() as api:
        time.sleep(0.5)
        assert api.get("/api/lotes").json()[0]["cancelada"] == 1


# --------------------------------------------------------------------------- fila
def test_disco_cheio_nao_mata_a_fila_nem_perde_o_que_foi_pago(com_falso, monkeypatch):  # noqa: F811
    from verum.fila import fila

    api, tema, falso = com_falso
    falso.respostas.append(BOA)
    faltam, gravar = [4], fila._gravar_extracao

    def cheio(*a):
        if faltam[0]:
            faltam[0] -= 1
            raise OperationalError("INSERT", {}, Exception("database or disk is full"))
        return gravar(*a)

    monkeypatch.setattr(fila, "_gravar_extracao", cheio)
    api.post("/api/lotes", json={"tema_id": tema})
    esperar(api)
    assert _docs(api, tema)["contagem"] == {"extraido": 3} and len(falso.pedidos) == 3
    assert all(t.is_alive() for t in fila._threads)


def test_regra_lenta_nao_tranca_o_banco(com_exemplos, monkeypatch):
    from verum import regras

    api, tema = com_exemplos
    api.post(f"/api/temas/{tema}/regras", json={"nome": "r", "codigo": "def verificar(doc):\n    return None"})
    rodar = regras.rodar

    def durante(*a):
        with banco.escrever() as s:  # com a leitura aberta, isto falharia
            s.connection().exec_driver_sql("PRAGMA busy_timeout=200")
            s.connection().exec_driver_sql("UPDATE temas SET descricao = 'gravou'")
        return rodar(*a)

    monkeypatch.setattr(regras, "rodar", durante)
    assert api.get(f"/api/temas/{tema}/inconsistencias").status_code == 200
    assert api.get("/api/temas").json()[0]["descricao"] == "gravou"


# --------------------------------------------------------------------- documentos
def test_pdf_que_sumiu_pode_ser_devolvido(com_exemplos):
    api, tema = com_exemplos
    d = _docs(api, tema)["itens"][0]
    pdf = next((config().dados / "documentos" / d["id"]).glob("*.pdf"))
    conteudo = pdf.read_bytes()
    pdf.unlink()
    (config().dados / "entrada" / "outro-nome.pdf").write_bytes(conteudo)
    r = api.post("/api/entrada/importar", json={"tema_id": tema}).json()[0]
    assert r["resultado"] == "incluido" and r["id"] == d["id"]
    assert api.get(f"/api/documentos/{d['id']}/pdf").content == conteudo


def test_arquivos_de_mesmo_nome_nao_se_confundem(com_exemplos):
    api, _ = com_exemplos
    tema = api.post("/api/temas", json={"nome": "Outro", "modelo_pronto": "homicidio"}).json()["id"]
    for i in (1, 2):
        pasta = config().dados / "entrada" / f"proc{i}"
        pasta.mkdir()
        (pasta / "sentenca.pdf").write_bytes((EXEMPLOS / f"processo-ficticio-0{i}.pdf").read_bytes())
    r = api.post("/api/entrada/importar", json={"tema_id": tema}).json()
    assert [x["nome"] for x in r] == ["proc1 - sentenca.pdf", "proc2 - sentenca.pdf"]
    esperar(api)
    api.post("/api/lotes", json={"tema_id": tema, "provedor": "demo", "modelo": "demonstracao"})
    esperar(api)
    dados = json.loads(api.get(f"/api/temas/{tema}/exportar?formato=json").content)
    assert {d["documento"] for d in dados["documentos"]} == {x["id"] for x in r}


def test_correcao_com_dois_numeros_e_recusada(com_exemplos):
    api, tema = com_exemplos
    e = _docs(api, tema)["itens"][0]["extracao"]["id"]
    for valor in ("34 ou 35", "34,7"):
        r = api.put(f"/api/extracoes/{e}/avaliacoes", json=[
            {"caminho": "vitimas[0].idade", "resultado": "incorreto", "valor_corrigido": valor}])
        assert r.status_code == 422, valor


def test_duas_copias_ao_mesmo_tempo(api):
    """A do dia e a que a pessoa pediu: uma não pode estragar a outra e acusar o banco."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as p:
        feitas = [f.result() for f in [p.submit(copias.fazer, "manual") for _ in range(3)]]
    assert len(set(feitas)) == 3, "no mesmo segundo, uma apagaria a outra"
    assert not copias.problema
    assert all(banco.integro(f) == "" for f in set(feitas))
