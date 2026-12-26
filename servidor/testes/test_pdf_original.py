"""O modelo lê o PDF, em vez do texto reconhecido aqui."""

import base64
import json

import pypdfium2 as pdfium
import pytest
from conftest import EXEMPLOS, esperar
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from test_fluxo import _docs, com_falso  # noqa: F401  (é uma fixture)

from verum import banco, texto
from verum.extrair import vai_original
from verum.modelos import Extracao
from verum.nucleo import instrucoes
from verum.nucleo.citacao import conferir_saida
from verum.provedores import anthropic, base, compativel, gemini, openai

DIGITALIZADO = EXEMPLOS / "processo-ficticio-04-digitalizado.pdf"
NATIVO = EXEMPLOS / "processo-ficticio-01.pdf"
BOA = {"a": {"x": "ok"}, "b": {"n": 1}}


@pytest.fixture
def sem_tesseract(monkeypatch):
    def nao(_):
        raise AssertionError("não era para usar o OCR")
    monkeypatch.setattr(texto, "ocr", nao)


def _enviar(api, tema, arquivo):
    r = api.post("/api/documentos", data={"tema_id": tema}, files={"arquivos": (arquivo.name, arquivo.read_bytes())})
    assert r.status_code < 300, r.text
    esperar(api)
    return next(d for d in _docs(api, tema)["itens"] if d["nome"] == arquivo.name)


def test_quem_recebe_o_que():
    assert not vai_original("texto", "openai", "ocr")
    assert vai_original("digitalizados", "openai", "sem_ocr") and vai_original("digitalizados", "gemini", "ocr_alheio")
    assert not vai_original("digitalizados", "openai", "nativo")
    assert vai_original("original", "openai", "nativo")
    assert not vai_original("original", "demo", "nativo"), "a demonstração só lê texto"


def test_as_instrucoes_do_original_nao_falam_em_marcador():
    assert "[página" not in instrucoes.SISTEMA_ORIGINAL
    assert "contando a primeira como 1" in instrucoes.SISTEMA_ORIGINAL
    assert instrucoes.SISTEMA.count("\n") == instrucoes.SISTEMA_ORIGINAL.count("\n")


def test_digitalizado_vai_como_imagem_e_o_resto_como_texto(com_falso, sem_tesseract):  # noqa: F811
    api, tema, falso = com_falso
    falso.respostas.append({"a": {"x": "ok", "x__explicacao": {"pagina": 1, "trecho": "carimbo ilegível"}}, "b": {"n": 1}})
    explica = {"type": "object", "properties": {"pagina": {"type": "integer"}, "trecho": {"type": "string"}}}
    r = api.post(f"/api/temas/{tema}/dicionarios", json={"esquema": {"type": "object", "properties": {
        "a": {"type": "object", "properties": {"x": {"type": "string"}, "x__explicacao": explica}},
        "b": {"type": "object", "properties": {"n": {"type": "integer"}}}}}})
    assert r.status_code < 300, r.text
    api.patch("/api/configuracoes", json={"envio": "digitalizados"})
    d = _enviar(api, tema, DIGITALIZADO)
    assert d["origem_texto"] == "sem_ocr" and d["situacao"] != "erro"
    est = api.post("/api/lotes/estimar", json={"tema_id": tema}).json()
    assert (est["documentos"], est["originais"]) == (4, 1)

    api.post("/api/lotes", json={"tema_id": tema})
    esperar(api)
    pedidos = [p["corpo"]["messages"][-1]["content"] for p in falso.pedidos]
    com_imagem = [c for c in pedidos if isinstance(c, list)]
    assert len(pedidos) == 4 and len(com_imagem) == 1
    fotos = [p for p in com_imagem[0] if p["type"] == "image_url"]
    assert len(fotos) == d["paginas"]
    assert base64.b64decode(fotos[0]["image_url"]["url"].split(",")[1])[:3] == b"\xff\xd8\xff"

    r = api.get(f"/api/documentos/{d['id']}/revisao").json()
    assert r["extracao"]["enviado"] == "original"
    x = next(v["explicacao"] for v in r["variaveis"] if v["variavel"] == "x")
    assert x["sem_texto"] and not x["conferido"]
    for doc in _docs(api, tema)["itens"]:
        api.post(f"/api/extracoes/{doc['extracao']['id']}/aprovar-restantes")
    modos = {c["enviado"]: c["documentos"] for c in api.get(f"/api/temas/{tema}/painel").json()["comparacao"]}
    assert modos == {"original": 1, "texto": 3}


def test_voltar_ao_texto_faz_o_ocr_que_faltava(com_falso):  # noqa: F811
    api, tema, falso = com_falso
    falso.respostas.append(BOA)
    api.patch("/api/configuracoes", json={"envio": "digitalizados"})
    d = _enviar(api, tema, DIGITALIZADO)
    api.post("/api/lotes", json={"tema_id": tema, "documentos": [d["id"]], "envio": "texto"})
    esperar(api)
    assert next(x for x in _docs(api, tema)["itens"] if x["id"] == d["id"])["origem_texto"] == "ocr"
    assert len(falso.pedidos) == 1 and isinstance(falso.pedidos[0]["corpo"]["messages"][-1]["content"], str)
    with banco.ler() as s:
        assert s.scalars(select(Extracao.enviado)).all() == ["texto"]


def test_ocr_que_nao_achou_nada_tem_outra_chance(com_falso, monkeypatch):  # noqa: F811
    api, tema, _ = com_falso
    monkeypatch.setattr(texto, "ocr", lambda _: "")
    d = _enviar(api, tema, DIGITALIZADO)
    assert d["situacao"] == "erro"
    api.patch("/api/configuracoes", json={"envio": "original"})
    esperar(api)
    d = next(x for x in _docs(api, tema)["itens"] if x["id"] == d["id"])
    assert (d["situacao"], d["origem_texto"], d["erro"]) == ("aguardando", "sem_ocr", "")


def test_pdf_em_branco_continua_recusado(tmp_path):
    vazio = tmp_path / "vazio.pdf"
    doc = pdfium.PdfDocument.new()
    doc.new_page(300, 300)
    doc.save(vazio)
    with pytest.raises(texto.PdfRuim):
        texto.ler(vazio, com_ocr=False)


def test_foto_com_texto_de_outro_programa(tmp_path):
    """O PDF do tribunal já vem com um OCR, às vezes péssimo. Continua sendo digitalizado."""
    doc = pdfium.PdfDocument(DIGITALIZADO)
    pagina = doc[0]
    nativo = pdfium.PdfDocument(NATIVO)
    assert texto.ler(NATIVO).origem == "nativo"
    fonte = pdfium.raw.FPDFText_LoadStandardFont(doc, b"Helvetica")
    obj = pdfium.raw.FPDFPageObj_CreateTextObj(doc, fonte, 8.0)
    letras = [ord(c) for c in "texto que outro programa reconheceu, com muitos erros de leitura"] + [0]
    pdfium.raw.FPDFText_SetText(obj, (pdfium.raw.FPDF_WCHAR * len(letras))(*letras))
    pdfium.raw.FPDFPage_InsertObject(pagina, obj)
    pagina.gen_content()
    novo = pdfium.PdfDocument.new()
    novo.import_pages(doc, [0])
    novo.save(tmp_path / "a.pdf")
    nativo.close()
    assert texto.ler(tmp_path / "a.pdf").origem == "ocr_alheio"


def test_pagina_deitada(tmp_path):
    im = Image.new("L", (1240, 1754), 255)
    escrita = ImageDraw.Draw(im)
    frase = "O juiz condenou o acusado na comarca de Serra Clara"
    for n in range(22):
        escrita.text((90, 90 + n * 65), f"{frase}, linha {n}.", fill=0, font=ImageFont.load_default(32))
    im.rotate(90, expand=True).save(tmp_path / "deitada.pdf", resolution=150)
    assert "comarca de Serra Clara" in texto.ler(tmp_path / "deitada.pdf").texto


def test_citacao_em_pagina_sem_texto():
    def conferir(trecho, pagina, lido, original=True):
        v = {"x": "1", "x__explicacao": {"pagina": pagina, "trecho": trecho}}
        conferir_saida(v, lido, original)
        return v["x__explicacao"]

    escrito = "o réu foi condenado a dez anos de reclusão em regime fechado, por maioria de votos"
    lido = f"[página 1]\n{escrito}\n\n[página 2]\n"
    assert conferir("foi condenado a dez anos", 1, lido)["conferido"]
    assert conferir("assinado pelo escrivão", 2, lido)["sem_texto"]
    assert "sem_texto" not in conferir("foi absolvido por falta de provas", 1, lido), "a página tem texto: é invenção"
    assert "sem_texto" not in conferir("assinado pelo escrivão", 2, lido, original=False)


def test_formato_de_cada_provedor():
    p = base.Pedido("m", "s", "leia", {}, arquivo=NATIVO)
    pdf = base64.b64encode(NATIVO.read_bytes()).decode()
    arquivo, texto_ = openai._entrada(p)[0]["content"]
    assert arquivo["file_data"] == f"data:application/pdf;base64,{pdf}" and texto_["text"] == "leia"
    assert "ficticio" not in json.dumps(arquivo["filename"]), "o nome do arquivo não sai daqui"
    assert anthropic._conteudo(p)[0]["source"] == {"type": "base64", "media_type": "application/pdf", "data": pdf}
    assert gemini._conteudo(p)[0]["parts"][0]["inline_data"]["data"] == pdf
    assert sum(x["type"] == "image_url" for x in compativel._conteudo(p)) == texto.contar_paginas(NATIVO)


def test_grande_demais_para_antes_de_pagar(monkeypatch):
    monkeypatch.setattr(base, "PDF_MAXIMO", 100)
    with pytest.raises(base.ErroDoProvedor, match="leitura por texto") as e:
        base.pdf_em_base64(NATIVO)
    assert e.value.tipo == "grande"
