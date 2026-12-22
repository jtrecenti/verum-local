"""Defeitos achados na terceira revisão: nomes, páginas ruins, planilha, terminal e isolamento."""

import csv
import io
import json
import subprocess
import sys
import zipfile

import openpyxl
import pytest
from conftest import EXEMPLOS, esperar
from test_fluxo import _docs, com_falso  # noqa: F401  (é uma fixture)

from verum import armazenamento, cli, regras, texto
from verum.nucleo import esquema, planilha
from verum.provedores.base import traduzir

PDF = (EXEMPLOS / "processo-ficticio-01.pdf").read_bytes()


@pytest.mark.parametrize(("nome", "guardado"), [
    ("Proc. " + "b" * 230, "Proc. " + "b" * 190 + ".pdf"),
    ("0001234-56.2020.8.26.0100", "0001234-56.2020.8.26.0100.pdf"),
    ("Sentença.PDF", "Sentença.PDF"), (" . ", "documento.pdf"), ("é" * 150 + ".pdf", "é" * 98 + ".pdf"),
])
def test_nome_sempre_termina_em_pdf_e_cabe(nome, guardado):
    assert armazenamento.nome_seguro(nome) == guardado
    assert len(guardado.encode()) <= 200


def test_numero_cnj_como_nome_de_arquivo(api):
    tema = api.post("/api/temas", json={"nome": "T"}).json()["id"]
    r = api.post("/api/documentos", data={"tema_id": tema}, files={"arquivos": ("0001234-56.2020.8.26.0100", PDF)})
    esperar(api)
    assert armazenamento.pdf(r.json()[0]["id"])
    assert _docs(api, tema)["contagem"] == {"aguardando": 1}


def test_pagina_danificada_nao_leva_as_outras(monkeypatch, api):
    de_verdade = texto._pagina

    def ruim(doc, i):
        if i == 1:
            raise texto.PaginaRuim("A página 2 está danificada e não abre.")
        return de_verdade(doc, i)

    monkeypatch.setattr(texto, "_pagina", ruim)
    lido = texto.ler(EXEMPLOS / "processo-ficticio-01.pdf")
    assert "[página 2]\n(página danificada" in lido.texto and "[página 3]" in lido.texto
    tema = api.post("/api/exemplos").json()["tema_id"]
    esperar(api)
    r = api.get(f"/api/documentos/{_docs(api, tema)['itens'][0]['id']}/paginas/2.png")
    assert r.status_code == 422 and "danificada" in r.json()["detail"]


def test_emoji_cortado_nao_derruba_a_exportacao():
    e = {"type": "object", "properties": {"x": {"type": "string"}}}
    saida, _ = esquema.normalizar(e, {"x": "ok \ud83d fim"})
    assert saida == {"x": "ok  fim"}
    registros = [{"arquivo": "a.pdf", "documento": "a1", "saida": {"x": "ainda \ud83d aqui"}}]
    openpyxl.load_workbook(io.BytesIO(planilha.para_excel(e, registros)))
    planilha.para_csv(e, registros)
    planilha.para_json(e, registros)


TEXTO = {"type": "string"}


def _lista(**p):
    return {"type": "array", "items": {"type": "object", "properties": p}}


def test_nomes_que_colidem_na_planilha():
    e = {"type": "object", "properties": {
        "arquivo": TEXTO, "partes": _lista(nome=TEXTO, documento=TEXTO), "documentos": _lista(tipo=TEXTO),
        "autor": {"type": "object", "properties": {"advogados": _lista(nome=TEXTO)}},
        "reu": {"type": "object", "properties": {"advogados": _lista(nome=TEXTO)}}}}
    r = {"arquivo": "a.pdf", "documento": "a1", "modelo": "m", "saida": {
        "arquivo": "meu", "partes": [{"nome": "Ana", "documento": "123"}], "documentos": [{"tipo": "RG"}],
        "autor": {"advogados": [{"nome": "Bia"}]}, "reu": {"advogados": [{"nome": "Caio"}]}}}
    abas = {n: (c, linhas) for n, c, linhas in planilha.tabelas(e, [r])}
    assert abas["dados"] == (["arquivo", "documento", "dados.arquivo"], [["a.pdf", "a1", "meu"]])
    assert abas["partes"][0] == ["arquivo", "documento", "n_partes", "nome", "partes.documento"]
    assert abas["autor_advogados"][1][0][-1] == "Bia" and abas["reu_advogados"][1][0][-1] == "Caio"
    assert abas["lista_documentos"][1][0][-1] == "RG" and "modelo" in abas["documentos"][0]


@pytest.mark.parametrize(("valor", "no_csv"), [
    ("-2+3+cmd|' /C calc'!A0", "'-2+3+cmd|' /C calc'!A0"), ("+55 (11) 91234-5678", "+55 (11) 91234-5678"),
    ("-5", "-5"), ("=1+1", "'=1+1"), ("- item", "'- item"),
])
def test_formula_no_csv(valor, no_csv):
    e = {"type": "object", "properties": {"x": TEXTO}}
    z = planilha.para_csv(e, [{"arquivo": "a", "documento": "b", "saida": {"x": valor}}])
    dados = zipfile.ZipFile(io.BytesIO(z)).read("dados.csv").decode("utf-8-sig")
    assert list(csv.reader(io.StringIO(dados)))[1][2] == no_csv


def test_celula_que_o_excel_nao_aceita_avisa():
    e = {"type": "object", "properties": {"x": TEXTO, "y": TEXTO, "z": {"type": "array", "items": {"type": "boolean"}}}}
    b = planilha.para_excel(e, [{"arquivo": "a", "documento": "b", "saida": {"x": "a" * 40_000, "y": "#N/A", "z": [True, False]}}])
    aba = openpyxl.load_workbook(io.BytesIO(b))["dados"]
    assert len(aba["C2"].value) == 32_767 and "cortado" in aba["C2"].value[-70:]
    assert aba["D2"].data_type == "s" and aba["E2"].value == "sim; não"


# --------------------------------------------------------------------------- segurança
def test_origem_https_atras_de_proxy(api):
    assert api.post("/api/temas", json={"nome": "A"}, headers={"Origin": "https://localhost"}).status_code == 201
    for fora in ("https://localhost.mau.com", "null", "http://localhost:9999"):
        assert api.post("/api/temas", json={"nome": "B"}, headers={"Origin": fora}).status_code == 403


@pytest.mark.skipif(sys.platform != "linux", reason="depende do limite de arquivos do Linux")
def test_a_segunda_barreira_segura_sozinha(tmp_path):
    """Como se alguém tivesse passado pela primeira, com open e import nas mãos."""
    segredo = tmp_path / "chave.json"
    segredo.write_text("sk-mentira")
    for codigo in (f"open({str(segredo)!r}).read()", "open('/proc/self/environ').read()",
                   "__import__('_socket').socket()"):
        pedido = {"regras": [{"id": 1, "codigo": f"def verificar(doc):\n    return str({codigo})"}],
                  "documentos": [{"id": "d", "dados": "{}"}], "funcoes": ["str", "open", "__import__"]}
        p = subprocess.run([sys.executable, "-I", "-S", "-c", regras._EXECUTOR, "10", str(regras.MEMORIA)],
                           input=json.dumps(pedido).encode(), capture_output=True, env={})
        r = json.loads(p.stdout)[0]
        assert not r["achados"] and r["erro"], r


def test_regra_que_devolve_lista_vazia_ou_zero_nao_acusa(com_exemplos):
    api, tema = com_exemplos
    for nada in ("[]", "0", "None", "''", "False"):
        r = api.post(f"/api/temas/{tema}/regras/testar", json={"codigo": f"def verificar(doc):\n    return {nada}"})
        assert r.json()["achados"] == [], nada


def test_pedaco_de_chave_nao_sobra_no_erro(pastas, monkeypatch):
    chave = "sk-mentira-" + "a1B2" * 12
    monkeypatch.setenv("OPENAI_API_KEY", chave)

    class Erro(Exception):
        status_code = 400

    mensagem = traduzir(Erro("x" * 270 + " " + chave), "OpenAI").mensagem
    assert "sk-mentira" not in mensagem


# --------------------------------------------------------------------------- terminal
@pytest.fixture
def terminal(monkeypatch, capsys):
    """Roda ``verum ...`` contra o servidor do teste: ``(código, saída, erro)``."""
    import httpx

    def ligar(api):
        def pedir(metodo, url, timeout=None, **k):
            return api.request(metodo, url.split("8321", 1)[1], **k)

        monkeypatch.setattr(httpx, "request", pedir)

        def rodar(*args):
            capsys.readouterr()
            monkeypatch.setattr(sys, "argv", ["verum", *map(str, args)])
            codigo = 0
            try:
                cli.principal()
            except SystemExit as e:
                codigo = e.code
            saiu = capsys.readouterr()
            return codigo, saiu.out, saiu.err

        return rodar

    return ligar


def test_terminal_diz_quando_a_extracao_falhou(com_falso, terminal):  # noqa: F811
    api, tema, falso = com_falso
    falso.respostas.append((401, "invalid key"))
    codigo, saida, erro = terminal(api)("extrair", "--tema", tema, "--esperar", "--json")
    assert codigo == 1 and "3 de 3 documentos não foram extraídos" in json.loads(erro)["erro"]
    assert json.loads(saida)["feita"] == 0


def test_terminal_importar(api, terminal, tmp_path):
    v, tmp_path = terminal(api), tmp_path / "meus"
    tmp_path.mkdir()
    tema = api.post("/api/temas", json={"nome": "T"}).json()["id"]
    assert v("importar", "--tema", tema, tmp_path, "--json")[0] == 1, "pasta sem PDF"
    (tmp_path / "BOM.PDF").write_bytes(PDF)
    assert v("importar", "--tema", tema, tmp_path, "--json")[0] == 0
    (tmp_path / "ruim.pdf").write_bytes(b"nada")
    codigo, saida, erro = v("importar", "--tema", tema, tmp_path, "--json")
    assert codigo == 1 and "1 de 2 recusados: ruim.pdf" in erro and len(json.loads(saida)) == 2


def test_terminal_exportar_conta_o_que_ficou_de_fora(com_exemplos, terminal, tmp_path):
    api, tema = com_exemplos
    v = terminal(api)
    antigo = api.get(f"/api/dicionarios/{api.get('/api/temas').json()[0]['dicionario_ativo']['id']}").json()["esquema"]
    api.post(f"/api/temas/{tema}/dicionarios", json={"esquema": antigo | {"title": "v2"}})
    antigo["properties"]["extra"] = {"type": "object", "properties": {"y": {"type": "string"}}}
    api.post(f"/api/temas/{tema}/dicionarios", json={"esquema": antigo})
    codigo, _, erro = v("extrair", "--tema", tema, "--esperar", "--json")
    assert codigo == 1 and "--todos" in erro
    um = _docs(api, tema)["itens"][0]["id"]
    assert v("extrair", "--tema", tema, "--documento", um, "--esperar", "--json")[0] == 0
    codigo, saida, erro = v("exportar", "--tema", tema, "--saida", tmp_path / "x.xlsx", "--json")
    assert codigo == 0 and json.loads(saida)["de_outra_versao"] == 4 and "4 documento(s)" in erro


def test_terminal_copia_sem_servidor(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(sys, "argv", ["verum", "copia", str(tmp_path / "c.zip"), "--json", "--servidor", "http://127.0.0.1:9"])
    with pytest.raises(SystemExit) as e:
        cli.principal()
    assert e.value.code == 1 and "não terminou" in json.loads(capsys.readouterr().err)["erro"]
    assert not list(tmp_path.iterdir())
