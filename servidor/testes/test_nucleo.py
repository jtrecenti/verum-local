import io
import json
import zipfile

import openpyxl
import pytest

from verum import catalogo
from verum.nucleo import citacao, esquema, planilha
from verum.nucleo.corte import cortar
from verum.nucleo.numeros import ler_numero
from verum.nucleo.revisao import achatar, aplicar_correcoes, derivar
from verum.prontos import DECISAO, HOMICIDIO

PEQUENO = {
    "type": "object",
    "properties": {
        "titulo": {"type": "string"},
        "dados": {"type": "object", "properties": {
            "data": {"type": "string", "description": "Data do fato"},
            "data__explicacao": {"type": "object", "properties": {
                "pagina": {"type": "integer"}, "trecho": {"type": "string"}}},
            "tipo": {"type": "string", "enum": ["Sim", "Não"]},
            "valor": {"type": "number"}, "ok": {"type": "boolean"},
            "marcas": {"type": "array", "items": {"type": "string"}},
        }},
        "pessoas": {"type": "array", "items": {"type": "object", "properties": {
            "nome": {"type": "string"}, "idade": {"type": "integer"}}}},
    },
}


@pytest.mark.parametrize("pronto", [HOMICIDIO, DECISAO, PEQUENO])
def test_dicionarios_prontos_sao_validos(pronto):
    assert esquema.validar(pronto) == []


@pytest.mark.parametrize(("ruim", "trecho"), [
    ([], "objeto JSON"), ({}, "nenhum campo"),
    ({"properties": {"Nome Feio": {"type": "string"}}}, "nome inválido"),
    ({"properties": {"a": {"type": "banana"}}}, "não existe"),
    ({"properties": {"a": {"type": "string", "enum": []}}}, "sem nenhuma categoria"),
    ({"properties": {"a__explicacao": {"type": "string"}}}, "reservado"),
    ({"properties": {"a": {"type": "object", "properties": {}}}}, "nenhum campo"),
])
def test_validar_explica_o_problema(ruim, trecho):
    assert trecho in " ".join(esquema.validar(ruim))


def test_transporte_fecha_todos_os_objetos():
    def conferir(no):
        if isinstance(no, dict):
            if no.get("type") == "object":
                assert no["additionalProperties"] is False
                assert no["required"] == list(no["properties"])
            for v in no.values():
                conferir(v)
        elif isinstance(no, list):
            for v in no:
                conferir(v)

    conferir(esquema.para_transporte(HOMICIDIO))
    sem_nulos = esquema.para_transporte(HOMICIDIO, nulos=False)
    conferir(sem_nulos)
    assert "anyOf" not in json.dumps(sem_nulos), "a Anthropic limita uniões a 16"


def test_normalizar_converte_e_avisa():
    saida, avisos = esquema.normalizar(PEQUENO, {
        "titulo": "  ", "dados": {"data": "01/02/2020", "tipo": "sim", "valor": "R$ 1.234,56", "ok": "não",
                                 "marcas": "uma", "data__explicacao": {"trecho": ""}},
        "pessoas": [{"nome": "Ana", "idade": "32 anos"}, {"nome": "Bia", "idade": "não sei"}],
    })
    assert saida["titulo"] is None
    assert saida["dados"] == {"data": "01/02/2020", "tipo": "Sim", "valor": 1234.56, "ok": False, "marcas": ["uma"]}
    assert saida["pessoas"] == [{"nome": "Ana", "idade": 32}, {"nome": "Bia", "idade": None}]
    assert any("não sei" in a for a in avisos)


@pytest.mark.parametrize(("texto", "certo"), [
    ("1.234.567", 1234567), ("1.234,5", 1234.5), ("1234.5", 1234.5), ("-3", -3), ("14 anos", 14), ("nada", None),
    ("0.125", 0.125), ("1,234.56", 1234.56), ("R$ 10.000", 10000), ("12,5%", 12.5), ("-R$ 3,20", -3.2), ("1,234,567", 1234567),
    # dois números não viram um terceiro
    ("10 anos e 6 meses", None), ("entre 10 e 12", None), ("34 ou 35", None), ("1.23.4", None), ("10-12", None),
    (12345678901234567890, 12345678901234567890), (7.0, 7), (float("nan"), None), (True, None),
])
def test_numeros_brasileiros(texto, certo):
    assert ler_numero(texto) == certo


def test_repartir_nao_perde_bloco():
    partes = esquema.repartir(HOMICIDIO, 3000)
    assert len(partes) > 1
    assert {n for p in partes for n in p["properties"]} == set(HOMICIDIO["properties"])
    assert esquema.repartir(HOMICIDIO, None) == [HOMICIDIO]


def test_comparar_versoes():
    nova = json.loads(json.dumps(PEQUENO))
    del nova["properties"]["titulo"]
    nova["properties"]["dados"]["properties"]["tipo"]["enum"].append("Talvez")
    nova["properties"]["pessoas"]["items"]["properties"]["sexo"] = {"type": "string"}
    d = esquema.comparar(PEQUENO, nova)
    assert d["removidas"] == ["titulo"] and d["incluidas"] == ["pessoas[].sexo"]
    assert d["alteradas"][0]["variavel"] == "dados.tipo"


SAIDA = {
    "titulo": "T",
    "dados": {"data": "01/02/2020", "data__explicacao": {"pagina": 1, "trecho": "x"}, "tipo": None,
              "valor": 5, "ok": True, "marcas": ["a", "b"]},
    "pessoas": [{"nome": "Ana", "idade": 3}, {"nome": "Bia", "idade": None}],
}


def test_achatar_e_corrigir():
    linhas = {x["caminho"]: x for x in achatar(PEQUENO, SAIDA)}
    assert "titulo" in linhas, "campo solto no topo também é revisado"
    assert linhas["dados.data"]["explicacao"]["pagina"] == 1
    assert linhas["pessoas[1].nome"]["chave"] == "pessoas[].nome"
    assert not any("explicacao" in c for c in linhas)
    nova = aplicar_correcoes(SAIDA, {"pessoas[1].nome": "Bianca", "dados.valor": None, "nao.existe": 1,
                                     "pessoas[9].nome": "z"})
    assert nova["pessoas"][1]["nome"] == "Bianca" and nova["dados"]["valor"] is None
    assert "nao" not in nova and SAIDA["pessoas"][1]["nome"] == "Bia"


def _derivar(antes, depois, avaliacoes, comparaveis=None):
    a, d = achatar(PEQUENO, antes), achatar(PEQUENO, depois)
    return derivar(d, a, avaliacoes, comparaveis or {x["chave"] for x in a + d})


def test_derivar_fora_de_lista():
    antes = {"titulo": "T", "dados": {"valor": 3, "tipo": "Não", "ok": True}}
    depois = {"titulo": " t ", "dados": {"valor": 9, "tipo": "Não", "ok": False}}
    avaliacoes = {"titulo": ("correto", False, None), "dados.valor": ("incorreto", True, 7),
                  "dados.tipo": ("parcial", True, "Sim"), "dados.ok": ("parcial", False, None),
                  "sumiu": ("correto", False, None)}
    assert _derivar(antes, depois, avaliacoes) == {
        "titulo": ("correto", None), "dados.valor": ("incorreto", 7), "dados.tipo": ("parcial", "Sim")}


def test_derivar_em_lista_exige_o_item_inteiro():
    def pessoas(*p):
        return {"pessoas": [{"nome": n, "idade": i} for n, i in p]}
    tudo = {f"pessoas[{i}].{c}": ("correto", False, None) for i in (0, 1) for c in ("nome", "idade")}
    antes = pessoas(("Ana", 30), ("Bia", 40))
    # as idades trocaram de dona: na mesma posição há o mesmo valor, e está errado
    assert _derivar(antes, pessoas(("Bia", 30), ("Ana", 40)), tudo) == {}
    # só a ordem mudou: vale tudo
    assert len(_derivar(antes, pessoas(("Bia", 40), ("Ana", 30)), tudo)) == 4
    # o modelo acertou o que a pessoa tinha corrigido
    corrigida = tudo | {"pessoas[0].idade": ("incorreto", True, 31)}
    assert _derivar(antes, pessoas(("Ana", 31)), corrigida)["pessoas[0].idade"] == ("correto", None)


def test_pergunta_diferente_nao_herda_resposta():
    novo = json.loads(json.dumps(PEQUENO))
    novo["properties"]["dados"]["properties"]["tipo"]["enum"] = ["Provido", "Desprovido"]
    iguais = esquema.mesma_pergunta(PEQUENO, novo)
    assert "dados.valor" in iguais and "dados.tipo" not in iguais
    assert _derivar({"dados": {"tipo": "Sim"}}, {"dados": {"tipo": "Provido"}},
                    {"dados.tipo": ("correto", False, None)}, iguais) == {}


TEXTO = "[página 1]\nEm 01/02/2020 o réu\nAGREDIU a vítima.\n\n[página 2]\nOutra coisa bem diferente aqui.\n\n[página 3]\nEm 01/02/2020 o réu fugiu, e a frase"


@pytest.mark.parametrize(("trecho", "pagina", "ok"), [
    ("o réu agrediu a vitima", 1, True), ("Outra coisa bem diferente", 2, True),
    ("Outra coisa bem diferente", 1, False), ("frase que não está lá", 1, False), ("réu", 1, False), (None, 1, False),
    ("Em 01/02/2020 o réu", 3, True), ("diferente aqui. Em 01/02", 2, True), ("diferente aqui. Em 01/02", 3, True),
    ("diferente aqui. Em 01/02", 1, False),
])
def test_citacao(trecho, pagina, ok):
    assert citacao.conferir(TEXTO, trecho, pagina).confere is ok


def test_corte_e_declarado():
    c = cortar("linha\n" * 1000, janela=1000)
    assert c.cortado and c.usados <= 2300 and c.totais == 6000
    assert not cortar("curto", janela=1000).cortado
    with pytest.raises(ValueError, match="dicionário"):
        cortar("x", janela=10, reserva=20)


def test_planilha():
    registros = [{"arquivo": "a.pdf", "documento": "a1", "saida": {**SAIDA, "titulo": "=HYPERLINK(1)"}, "avisos": []},
                 {"arquivo": "a.pdf", "documento": "b2", "saida": {}, "avisos": []}]
    livro = openpyxl.load_workbook(io.BytesIO(planilha.para_excel(PEQUENO, registros)))
    assert livro.sheetnames == ["dados", "pessoas", "documentos", "dicionario"]
    dados = [[c.value for c in linha] for linha in livro["dados"]]
    assert dados[0] == ["arquivo", "documento", "titulo", "dados.data", "dados.data__pagina", "dados.data__trecho",
                        "dados.tipo", "dados.valor", "dados.ok", "dados.marcas"]
    assert livro["dados"]["C2"].data_type == "s", "texto de documento nunca vira fórmula"
    assert dados[1][-1] == "a; b" and len(dados) == 3
    assert [[c.value for c in linha] for linha in livro["pessoas"]][1:] == [["a.pdf", "a1", 1, "Ana", 3], ["a.pdf", "a1", 2, "Bia", None]]
    z = zipfile.ZipFile(io.BytesIO(planilha.para_csv(PEQUENO, registros)))
    assert set(z.namelist()) == {"dados.csv", "pessoas.csv", "documentos.csv", "dicionario.csv"}
    assert "'=HYPERLINK" in z.read("dados.csv").decode("utf-8-sig")
    assert json.loads(planilha.para_json(PEQUENO, registros))["documentos"][0]["arquivo"] == "a.pdf"


def test_precos_por_faixa_e_data():
    from datetime import date

    assert catalogo.custo("openai", "gpt-6-luna", 1_000_000, 0) == pytest.approx(0.20)
    assert catalogo.custo("openai", "gpt-6-luna", 100_000, 0) == pytest.approx(0.01)
    assert catalogo.custo("gemini", "gemini-3.8-flash", 1_000_000, 0, date(2026, 12, 31)) == pytest.approx(0.75)
    assert catalogo.custo("gemini", "gemini-3.8-flash", 1_000_000, 0, date(2027, 1, 1)) == pytest.approx(1.5)
    assert catalogo.custo("openai", "desconhecido", 1, 1) is None, "preço desconhecido não é zero"
    assert catalogo.custo("openai", "x", 1_000_000, 0, precos={"openai:x": {"entrada": 3, "saida": 1}}) == 3
