"""Chama os provedores de verdade. Desligado por padrão, porque gasta (menos de US$ 0,10).

    VERUM_TESTES_REAIS=1 uv run pytest -m reais -s

Lê OPENAI_API_KEY, ANTHROPIC_API_KEY e GEMINI_API_KEY do ambiente.
"""

import os
from pathlib import Path

import pytest

from verum import chaves, texto
from verum.extrair import extrair
from verum.prontos import HOMICIDIO

pytestmark = [
    pytest.mark.reais,
    pytest.mark.skipif(not os.environ.get("VERUM_TESTES_REAIS"), reason="gasta dinheiro"),
]
EXEMPLOS = Path(__file__).parent.parent / "verum" / "exemplos"
MODELOS = [
    ("openai", "gpt-6-luna"), ("openai", "gpt-6.1-terra"),
    ("anthropic", "claude-haiku-5-5"), ("anthropic", "claude-sonnet-5-6"),
    ("gemini", "gemini-3.5-flash-lite"), ("gemini", "gemini-3.8-flash"), ("gemini", "gemini-4-hydrogen"),
]


@pytest.mark.parametrize(("provedor", "modelo"), MODELOS)
def test_extracao_de_verdade(provedor, modelo):
    if not os.environ.get(chaves.VARIAVEIS[provedor]):
        pytest.skip("sem chave")
    lido = texto.ler(EXEMPLOS / "processo-ficticio-03.pdf")
    r = extrair(HOMICIDIO, lido.texto, provedor=provedor, modelo=modelo)
    explicacoes = [
        v for bloco in r.saida.values() if isinstance(bloco, dict)
        for k, v in bloco.items() if k.endswith("__explicacao")
    ]
    print(f"\n{modelo}: {r.tokens_entrada}+{r.tokens_saida} tokens, US$ {r.custo_usd:.5f}, "
          f"{r.segundos}s, {r.leituras} leitura(s), avisos={r.avisos}, "
          f"citações conferidas: {sum(e['conferido'] for e in explicacoes)}/{len(explicacoes)}, "
          f"motivação: {r.saida['processo']['motivacao']}")
    p, j = r.saida["processo"], r.saida["julgamento"]
    assert p["tipo_crime"] == "Homicídio tentado"
    assert (p["data_fato"], p["data_denuncia"]) == ("25/07/2022", "12/04/2022")
    assert p["motivacao"], "a motivação só está na narrativa: é aqui que se vê que leu"
    assert j["decisao_pronuncia"] == "Desclassificação"
    assert j["data_juri"] is None and j["pena_anos"] is None, "não pode inventar"
    assert [v["idade"] for v in r.saida["vitimas"]] == [41, 38]
    assert r.custo_usd > 0
    assert explicacoes and all(e["conferido"] for e in explicacoes)


@pytest.mark.parametrize(
    ("provedor", "modelo"),
    [("openai", "gpt-6-luna"), ("anthropic", "claude-haiku-5-5"), ("gemini", "gemini-3.5-flash-lite")],
)
def test_dicionario_grande(provedor, modelo):
    """200 variáveis, metade categóricas: cada provedor recusa isto de um jeito, e tem que passar."""
    if not os.environ.get(chaves.VARIAVEIS[provedor]):
        pytest.skip("sem chave")
    extras = {
        f"bloco_{b}": {
            "type": "object", "description": f"Bloco {b} de perguntas de conferência.",
            "properties": {
                f"pergunta_{b}_{i}": {
                    "type": "string", "description": f"O documento cita o item {b}.{i}? " + "Detalhe. " * 8,
                    **({"enum": ["Sim", "Não", "Sem informação"]} if i % 2 else {}),
                } for i in range(25)
            },
        } for b in range(8)
    }
    grande = {"type": "object", "properties": {"processo": HOMICIDIO["properties"]["processo"], **extras}}
    lido = texto.ler(EXEMPLOS / "processo-ficticio-01.pdf")
    r = extrair(grande, lido.texto, provedor=provedor, modelo=modelo)
    print(f"\n{modelo}: {r.leituras} leitura(s), US$ {r.custo_usd:.4f}, {r.segundos}s, avisos={len(r.avisos)}")
    assert list(r.saida) == list(grande["properties"])
    assert r.saida["processo"]["data_fato"] == "14/03/2021"
