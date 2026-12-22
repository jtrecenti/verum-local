import io
import re
import time

import openpyxl
import pytest
from conftest import EXEMPLOS, esperar

from verum import texto
from verum.provedores import base


def _docs(api, tema, **k):
    return api.get("/api/documentos", params={"tema_id": tema, **k}).json()


def test_do_pdf_a_planilha(com_exemplos):
    api, tema = com_exemplos
    lista = _docs(api, tema)
    assert lista["contagem"] == {"extraido": 5}
    origens = {d["nome"]: d["origem_texto"] for d in lista["itens"]}
    assert origens["processo-ficticio-04-digitalizado.pdf"] == "ocr"
    assert origens["processo-ficticio-01.pdf"] == "nativo"

    doc = next(d for d in lista["itens"] if d["nome"] == "processo-ficticio-03.pdf")
    rev = api.get(f"/api/documentos/{doc['id']}/revisao").json()
    v = {x["caminho"]: x for x in rev["variaveis"]}
    assert v["vitimas[1].nome"]["valor"] == "Celina Tavares Milão"
    assert v["processo.data_fato"]["explicacao"]["conferido"] is True
    e = rev["extracao"]["id"]

    r = api.put(f"/api/extracoes/{e}/avaliacoes", json=[
        {"caminho": "processo.comarca", "resultado": "correto"},
        {"caminho": "vitimas[1].idade", "resultado": "incorreto", "valor_corrigido": "39 anos"},
        {"caminho": "pericia.data_laudo_necroscopico", "resultado": "incorreto", "tem_correcao": True},
    ])
    assert r.json()["avaliadas"] == 3
    assert _docs(api, tema)["contagem"]["em_revisao"] == 1
    api.post(f"/api/extracoes/{e}/aprovar-restantes")
    assert _docs(api, tema, situacao="revisado")["total"] == 1

    painel = api.get(f"/api/temas/{tema}/painel").json()
    idade = next(x for x in painel["variaveis"] if x["chave"] == "vitimas[].idade")
    assert (idade["correto"], idade["incorreto"]) == (1, 1)
    assert painel["comparacao"][0]["avaliadas"] == r.json()["variaveis"]

    x = api.get(f"/api/temas/{tema}/exportar")
    livro = openpyxl.load_workbook(io.BytesIO(x.content))
    vitimas = {linha[3]: linha for linha in livro["vitimas"].iter_rows(values_only=True)}
    assert vitimas["Celina Tavares Milão"][5] == 39, "sai o valor corrigido"
    j = api.get(f"/api/temas/{tema}/exportar", params={"formato": "json", "so_revisados": True}).json()
    assert len(j["documentos"]) == 1
    assert j["documentos"][0]["saida"]["pericia"]["data_laudo_necroscopico"] is None, "corrigir para vazio vale"

    inc = api.get(f"/api/temas/{tema}/inconsistencias").json()
    assert inc["total"] == 1
    assert next(r for r in inc["regras"] if r["achados"])["nome"] == "Denúncia antes do fato"


def test_reextrair_aproveita_a_revisao(com_exemplos):
    api, tema = com_exemplos
    doc = _docs(api, tema)["itens"][0]
    api.put(f"/api/extracoes/{doc['extracao']['id']}/avaliacoes", json=[
        {"caminho": "processo.comarca", "resultado": "incorreto", "valor_corrigido": "Certa"},
        {"caminho": "processo.data_fato", "resultado": "correto"}])
    api.post("/api/lotes", json={"tema_id": tema, "documentos": [doc["id"]]})
    esperar(api)
    v = {x["caminho"]: x["avaliacao"] for x in api.get(f"/api/documentos/{doc['id']}/revisao").json()["variaveis"]}
    assert v["processo.comarca"]["valor_corrigido"] == "Certa" and v["processo.comarca"]["derivada"]
    assert v["processo.data_fato"]["resultado"] == "correto"
    assert v["processo.numero_processo"] is None


def test_versoes_do_dicionario(com_exemplos):
    api, tema = com_exemplos
    v1 = api.get(f"/api/temas/{tema}/dicionarios").json()[0]
    esquema = api.get(f"/api/dicionarios/{v1['id']}").json()["esquema"]
    esquema["properties"]["processo"]["properties"]["cidade"] = {"type": "string", "description": "x"}
    v2 = api.post(f"/api/temas/{tema}/dicionarios", json={"esquema": esquema, "nota": "cidade"}).json()
    assert v2["numero"] == 2 and v2["ativo"]
    assert api.get(f"/api/dicionarios/{v1['id']}/comparar/{v2['id']}").json()["incluidas"] == ["processo.cidade"]
    assert api.get(f"/api/temas/{tema}/exportar").status_code == 409, "a versão nova ainda não extraiu nada"
    assert api.get(f"/api/temas/{tema}/exportar", params={"dicionario_id": v1["id"]}).status_code == 200
    assert api.post(f"/api/dicionarios/{v1['id']}/ativar").json()["ativo"]
    ruim = api.post(f"/api/temas/{tema}/dicionarios", json={"esquema": {"type": "object", "properties": {"A b": {}}}})
    assert ruim.status_code == 422 and "nome inválido" in ruim.json()["detail"]


def test_paginas_e_trecho(com_exemplos):
    api, tema = com_exemplos
    doc = next(d for d in _docs(api, tema)["itens"] if d["nome"] == "processo-ficticio-01.pdf")
    assert api.get(f"/api/documentos/{doc['id']}/paginas/1.png").content.startswith(b"\x89PNG")
    assert api.get(f"/api/documentos/{doc['id']}/paginas/9.png").status_code == 404
    caixas = api.get(f"/api/documentos/{doc['id']}/paginas/1/trecho", params={"texto": "Data do fato: 14/03/2021"}).json()
    assert caixas and all(0 <= c["x"] <= 1 and 0 <= c["y"] <= 1 and c["largura"] > 0 for c in caixas)
    assert "[página 2]" in api.get(f"/api/documentos/{doc['id']}/texto").text


def test_ocr_forcado_e_marcador_escrito_no_documento(tmp_path, pastas):
    from reportlab.pdfgen import canvas

    p = tmp_path / "x.pdf"
    c = canvas.Canvas(str(p))
    c.drawString(72, 700, "Texto [página 99] que tenta se passar por marcador nosso, com folga.")
    c.save()
    assert re.findall(r"\[página (\d+)\]", texto.ler(p).texto) == ["1"]
    lido = texto.ler(EXEMPLOS / "processo-ficticio-01.pdf", forcar_ocr=True)
    assert lido.origem == "ocr" and "Serra Clara" in lido.texto


# ----------------------------------------------------------------- provedor falso
@pytest.fixture
def com_falso(api, modelo_falso):
    api.put("/api/chaves/compativel", json={"chave": "chave-do-servidor-local", "url": modelo_falso.url})
    api.patch("/api/configuracoes", json={"provedor": "compativel", "modelo": "falso"})
    tema = api.post("/api/temas", json={"nome": "T"}).json()["id"]
    esquema = {"type": "object", "properties": {
        "a": {"type": "object", "properties": {"x": {"type": "string"}}},
        "b": {"type": "object", "properties": {"n": {"type": "integer"}}}}}
    api.post(f"/api/temas/{tema}/dicionarios", json={"esquema": esquema})
    for i in (1, 2, 5):
        nome = f"processo-ficticio-0{i}.pdf"
        api.post("/api/documentos", data={"tema_id": tema}, files={"arquivos": (nome, (EXEMPLOS / nome).read_bytes())})
    esperar(api)
    return api, tema, modelo_falso


def test_servidor_compativel(com_falso):
    api, tema, falso = com_falso
    falso.respostas.append('Claro! ```json\n{"a": {"x": "ok"}, "b": {"n": "7"}}\n```')
    est = api.post("/api/lotes/estimar", json={"tema_id": tema}).json()
    assert est["custo_usd"] is None and not est["sai_da_maquina"]
    api.post("/api/lotes", json={"tema_id": tema})
    esperar(api)
    rev = api.get(f"/api/documentos/{_docs(api, tema)['itens'][0]['id']}/revisao").json()
    assert [v["valor"] for v in rev["variaveis"]] == ["ok", 7]
    assert rev["extracao"]["custo_usd"] is None
    assert "Serra Clara" in str([p["corpo"] for p in falso.pedidos])


def test_chave_recusada_para_o_lote(com_falso):
    api, tema, falso = com_falso
    api.patch("/api/configuracoes", json={"paralelismo": 1})
    falso.respostas.append((401, "invalid key chave-do-servidor-local"))
    api.post("/api/lotes", json={"tema_id": tema})
    esperar(api)
    lote = api.get("/api/lotes").json()[0]
    assert (lote["erro"], lote["cancelada"]) == (1, 2), "não insiste com chave errada"
    assert "recusou a chave" in lote["interrompido"]
    assert "chave-do-servidor-local" not in api.get(f"/api/lotes/{lote['id']}").text
    # arrumou a chave: "pendentes" pega os três
    falso.respostas[:] = [{"a": {"x": "ok"}, "b": {"n": 1}}]
    assert api.post("/api/lotes", json={"tema_id": tema}).json()["documentos"] == 3
    esperar(api)
    assert _docs(api, tema)["contagem"] == {"extraido": 3}


def test_limite_de_requisicoes_espera_e_termina(com_falso):
    api, tema, falso = com_falso
    api.patch("/api/configuracoes", json={"paralelismo": 1})
    falso.respostas += [(429, "slow down", {"retry-after": "0.1"})] * 4 + [{"a": {"x": "ok"}, "b": {"n": 1}}]
    api.post("/api/lotes", json={"tema_id": tema})
    esperar(api)
    assert api.get("/api/lotes").json()[0]["feita"] == 3


def test_esquema_recusado_cai_para_pedacos_e_modo_livre(com_falso):
    api, tema, falso = com_falso
    doc = _docs(api, tema)["itens"][0]["id"]
    falso.respostas += [(400, "Schema is too complex for compilation."), (400, "The compiled grammar is too large"),
                        {"a": {"x": "livre"}}, {"b": {"n": 2}}]
    api.post("/api/lotes", json={"tema_id": tema, "documentos": [doc]})
    esperar(api)
    rev = api.get(f"/api/documentos/{doc}/revisao").json()
    assert [v["valor"] for v in rev["variaveis"]] == ["livre", 2]
    assert rev["extracao"]["leituras"] == 2


def test_teto_de_gasto_para_antes_de_gastar(com_falso):
    api, tema, falso = com_falso
    falso.respostas.append({"a": {"x": "ok"}, "b": {"n": 1}})
    api.patch("/api/configuracoes", json={"paralelismo": 1, "teto_mensal_usd": 1,
                                          "precos": {"compativel:falso": {"entrada": 900, "saida": 900}}})
    api.post("/api/lotes", json={"tema_id": tema})
    esperar(api)
    lote = api.get("/api/lotes").json()[0]
    assert (lote["feita"], lote["cancelada"]) == (2, 1) and "teto" in lote["interrompido"]


def test_cancelar(com_falso, monkeypatch):
    api, tema, falso = com_falso
    api.patch("/api/configuracoes", json={"paralelismo": 1})
    falso.respostas.append((503, "fora do ar"))
    api.post("/api/lotes", json={"tema_id": tema})
    fim = time.monotonic() + 20
    while not api.get("/api/lotes").json()[0]["aguardando"] and time.monotonic() < fim:
        time.sleep(0.1)
    lote = api.get("/api/lotes").json()[0]
    assert "instável" in lote["aguardando"], "a pessoa vê por que está esperando"
    api.post(f"/api/lotes/{lote['id']}/cancelar")
    esperar(api)
    assert api.get("/api/lotes").json()[0]["terminado"]


def test_corte_do_ollama_e_avisado(com_falso):
    api, tema, falso = com_falso
    from verum.chaves import Credencial
    from verum.provedores import Pedido, compativel

    falso.respostas.append({"a": {"x": "ok"}})
    r = compativel.chamar(Pedido("falso", "s", "x" * 50_000, {"properties": {}}), Credencial("", falso.url))
    assert "cortado" in r.avisos[0]


@pytest.mark.parametrize(("codigo", "texto_", "tipo"), [
    (401, "bad", "chave"), (429, "Rate limit", "limite"), (429, "insufficient_quota", "credito"),
    (400, "Your credit balance is too low", "credito"), (404, "no model", "modelo"), (529, "overloaded", "temporario"),
    (400, "prompt is too long: 300000 tokens", "grande"), (400, "The compiled grammar is too large", "complexidade"),
    (400, "API key not valid", "chave"), (400, "outra coisa", "configuracao"),
])
def test_traducao_de_erros(pastas, codigo, texto_, tipo):
    e = Exception(texto_)
    e.status_code = codigo
    assert base.traduzir(e, "X").tipo == tipo


def test_erros_de_uso_sao_claros(api):
    tema = api.post("/api/temas", json={"nome": "T"}).json()["id"]
    assert api.post("/api/temas", json={"nome": "t"}).status_code == 409
    assert "dicionário" in api.post("/api/lotes", json={"tema_id": tema}).json()["detail"]
    assert "nada" in api.post("/api/temas", json={"nome": "x", "nada": 1}).json()["detail"]
    assert api.get("/api/inexistente").status_code == 404
    assert api.post("/api/dicionarios/gerar", json={"objetivo": "algo bem descrito"}).status_code == 409


def test_busca_nao_muda_a_contagem_do_tema(api):
    tema = api.post("/api/exemplos").json()["tema_id"]
    r = api.get("/api/documentos", params={"tema_id": tema, "busca": "não existe"}).json()
    assert r["total"] == 0 and sum(r["contagem"].values()) == 5
    assert api.get("/api/documentos", params={"tema_id": tema, "busca": "FICTICIO-02"}).json()["total"] == 1
