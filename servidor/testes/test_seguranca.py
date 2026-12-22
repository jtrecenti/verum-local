import json
import stat

import pytest

from verum import regras
from verum.config import config


@pytest.mark.parametrize(("cabecalhos", "codigo"), [
    ({}, 200),
    ({"host": "127.0.0.1:8321"}, 200),
    ({"host": "[::1]:8321"}, 200),
    ({"host": "malvado.com"}, 403),
    ({"host": "localhost.malvado.com"}, 403),
    ({"origin": "http://localhost"}, 200),
    ({"origin": "https://malvado.com"}, 403),
    ({"origin": "null"}, 403),
    ({"origin": "http://localhost:3000"}, 403),
    ({"sec-fetch-site": "cross-site"}, 403),
    ({"sec-fetch-site": "same-origin"}, 200),
])
def test_so_atende_esta_maquina(api, cabecalhos, codigo):
    assert api.get("/api/temas", headers=cabecalhos).status_code == codigo


def test_host_extra_e_escolha_da_pessoa(ligar, monkeypatch):
    monkeypatch.setenv("VERUM_HOSTS", "minha-maquina.local")
    config.cache_clear()
    with ligar() as api:
        assert api.get("/api/temas", headers={"host": "minha-maquina.local"}).status_code == 200


def test_chave_nunca_volta(api):
    chave = "sk-muito-secreta-1234"
    r = api.put("/api/chaves/openai", json={"chave": f"  {chave}\n"})
    assert r.json()["final"] == "1234"
    for rota in ("/api/configuracoes", "/api/diagnostico", "/api/armazenamento"):
        assert chave not in api.get(rota).text
    arquivo = config().segredos / "chaves.json"
    assert json.loads(arquivo.read_text())["openai"]["chave"] == chave
    assert stat.S_IMODE(arquivo.stat().st_mode) == 0o600
    assert config().dados not in arquivo.parents
    assert api.delete("/api/chaves/openai").json()["configurada"] is False


def test_ambiente_vence_o_arquivo(api, monkeypatch):
    api.put("/api/chaves/gemini", json={"chave": "chave-do-arquivo-0001"})
    monkeypatch.setenv("GEMINI_API_KEY", "chave-do-ambiente-0002")
    c = next(p for p in api.get("/api/configuracoes").json()["provedores"] if p["id"] == "gemini")["chave"]
    assert (c["origem"], c["final"]) == ("ambiente", "0002")


@pytest.mark.parametrize("caminho", ["/../servidor/pyproject.toml", "/..%2f..%2fetc/passwd", "/%2e%2e/%2e%2e/etc/passwd"])
def test_interface_nao_serve_arquivo_de_fora(api, caminho):
    r = api.get(caminho)
    assert "root:" not in r.text and "hatchling" not in r.text


FUGAS = [
    "import os", "def verificar(doc):\n    import os", "def verificar(doc):\n    return open('/etc/passwd').read()",
    "def verificar(doc):\n    return doc.__class__.__mro__", "def verificar(doc):\n    return '{0.__class__}'.format(doc)",
    "def verificar(doc):\n    return getattr(doc, 'x')", "def verificar(doc):\n    return eval('1')",
    "def verificar(doc):\n    return re.sub('a', 'b', 'c')", "def verificar(doc):\n    return json.decoder",
    "def verificar(doc):\n    return builtins", "def verificar(doc):\n    return __import__('os')",
    "def verificar(doc):\n    return pedido", "def verificar(doc):\n    return vazio.__globals__",
    "def verificar(doc, x=1):\n    return None", "@data\ndef verificar(doc):\n    return None",
    "def verificar(doc):\n    try:\n        return 1\n    except Exception as e:\n        return e",
    "class A: pass", "def outra(doc):\n    return None", "async def verificar(doc):\n    return None",
    "def verificar(doc):\n    global x", "def verificar(doc):\n    return f'{doc.mro}'", "def verificar(doc:\n",
    "def verificar(doc):\n    return (yield)",
]


@pytest.mark.parametrize("codigo", FUGAS)
def test_regra_perigosa_nem_roda(codigo):
    with pytest.raises(regras.RegraRecusada):
        regras.conferir_codigo(codigo)


def test_processo_da_regra_nao_ve_as_chaves(monkeypatch):
    """Segunda barreira: mesmo se a primeira falhar, o ambiente está vazio e não se grava arquivo."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-nao-pode-aparecer")
    monkeypatch.setattr(regras, "conferir_codigo", lambda c: None)
    monkeypatch.setattr(regras, "FUNCOES", regras.FUNCOES | {"__import__", "open"})
    r = regras.rodar([
        {"id": 1, "codigo": "def verificar(doc):\n    return str(dict(__import__('os').environ))"},
        {"id": 2, "codigo": "def verificar(doc):\n    f = open('x', 'w'); f.write('a' * 99999); f.close()"},
    ], [{"id": "d", "dados": {}}])
    assert "sk-nao-pode-aparecer" not in json.dumps(r)
    assert not any(a for x in r if x["regra"] == 2 for a in x["achados"])


def test_regra_que_trava_nao_derruba_as_outras(monkeypatch):
    monkeypatch.setattr(regras, "SEGUNDOS", 1)
    r = {x["regra"]: x for x in regras.rodar([
        {"id": 1, "codigo": "def verificar(doc):\n    while True:\n        pass"},
        {"id": 2, "codigo": "def verificar(doc):\n    return 'achei'"},
        {"id": 3, "codigo": "def verificar(doc):\n    return doc['nao']['tem']"},
    ], [{"id": "d", "dados": {}}])}
    assert "demorou" in r[1]["erro"]
    assert r[2]["achados"] == [{"documento": "d", "motivo": "achei"}]
    assert "KeyError" in r[3]["erro"]
