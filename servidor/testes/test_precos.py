"""Preço de modelo novo, vindo das tabelas públicas. Nenhum teste daqui usa a internet."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from verum import catalogo, precos
from verum.config import config

DEV = {
    "google": {"models": {
        "gemini-novo": {"cost": {"input": 1.5, "output": 7.5}, "limit": {"context": 1_048_576, "output": 65_536}},
        "gemini-de-graca": {"cost": {"input": 0, "output": 0}, "limit": {"context": 1000, "output": 10}},
        "gemini-3.8-flash": {"cost": {"input": 99, "output": 99}, "limit": {}}}},
    "openai": {"models": {"gpt-novo": {
        "cost": {"input": 1, "output": 5, "tiers": [{"input": 2, "output": 8, "tier": {"type": "context", "size": 272_000}}]},
        "limit": {"context": 1_000_000, "output": 100_000}}}},
    "anthropic": {"models": {"claude-sem-preco": {"limit": {"context": 1}}}},
}
LITE = {
    "sample_spec": {"litellm_provider": "openai", "input_cost_per_token": 0, "output_cost_per_token": 0},
    "gemini/gemini-novo": {"litellm_provider": "gemini", "input_cost_per_token": 5e-6, "output_cost_per_token": 5e-6, "max_input_tokens": 1_000_000},
    "gemini/gemini-4-novo": {"alias_of": "gemini/gemini-novo"},
    "claude-novo": {"litellm_provider": "anthropic", "input_cost_per_token": 1e-7, "output_cost_per_token": 5e-7,
                    "input_cost_per_token_above_100k_tokens": 5e-7, "output_cost_per_token_above_100k_tokens": 2.5e-6, "max_input_tokens": 1_000_000},
    "azure/gpt-de-outro": {"litellm_provider": "openai", "input_cost_per_token": 1e-6, "output_cost_per_token": 1e-6},
    "vertex-x": {"litellm_provider": "vertex_ai", "input_cost_per_token": 1e-6, "output_cost_per_token": 1e-6},
}


@pytest.fixture
def tabelas(pastas, monkeypatch):
    respostas = {"/dev": DEV, "/lite": LITE}
    pedidos = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): ...

        def do_GET(self):
            pedidos.append((self.path, dict(self.headers)))
            r = respostas.get(self.path)
            b = r if isinstance(r, bytes) else json.dumps(r).encode()
            self.send_response(200 if r is not None else 500)
            self.send_header("content-length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_port}"
    monkeypatch.setenv("VERUM_BUSCAR_PRECOS", "true")
    monkeypatch.setenv("VERUM_PRECOS_URLS", f"{base}/dev {base}/lite")
    monkeypatch.setattr(precos, "_ultima_tentativa", float("-inf"))
    config.cache_clear()
    s.respostas, s.pedidos = respostas, pedidos
    yield s
    s.shutdown()


def test_acha_modelo_novo_e_o_apelido_dele(tabelas, api):
    r = api.get("/api/precos", params={"provedor": "gemini", "modelo": "gemini-novo"}).json()
    assert (r["entrada_usd"], r["saida_usd"], r["fonte"]) == (1.5, 7.5, "models.dev")
    assert 900_000 < r["janela"] < 1_048_576, "a janela também vem, com folga para a resposta"
    apelido = api.get("/api/precos", params={"provedor": "gemini", "modelo": "gemini-4-novo"}).json()
    assert (apelido["entrada_usd"], apelido["fonte"]) == (5.0, "LiteLLM")
    assert len(tabelas.pedidos) == 2, "uma busca serve para todos"
    assert not any("novo" in p or "x-goog-api-key" in str(c).lower() for p, c in tabelas.pedidos)


def test_faixas_de_documento_longo(tabelas):
    precos.garantir("openai", "gpt-novo")
    assert catalogo.custo("openai", "gpt-novo", 100_000, 0) == pytest.approx(0.1)
    assert catalogo.custo("openai", "gpt-novo", 300_000, 0) == pytest.approx(0.6)
    assert catalogo.custo("anthropic", "claude-novo", 200_000, 1_000_000) == pytest.approx(0.1 + 2.5)
    assert catalogo.custo("openai", "gpt-novo-2026-12-01", 100_000, 0) == pytest.approx(0.1), "versão datada"


def test_o_que_nao_presta_fica_sem_preco(tabelas):
    for p, m in [("gemini", "gemini-de-graca"), ("anthropic", "claude-sem-preco"), ("openai", "sample_spec"),
                 ("openai", "azure/gpt-de-outro"), ("openai", "vertex-x"), ("openai", "inexistente")]:
        assert precos.garantir(p, m) is None, m
    assert catalogo.custo("gemini", "gemini-de-graca", 1, 1) is None, "de graça desligaria o teto"


def test_o_catalogo_e_a_pessoa_valem_na_frente(tabelas, api):
    api.get("/api/precos", params={"provedor": "gemini", "modelo": "gemini-novo"})
    assert catalogo.custo("gemini", "gemini-3.8-flash", 1_000_000, 0) < 2
    meu = {"gemini:gemini-novo": {"entrada": 3, "saida": 3}}
    assert catalogo.custo("gemini", "gemini-novo", 1_000_000, 0, precos=meu) == 3


def test_sem_rede_nada_quebra_e_nao_insiste(tabelas, api):
    tabelas.respostas.clear()
    for _ in range(3):
        r = api.get("/api/precos", params={"provedor": "gemini", "modelo": "gemini-novo"})
        assert r.status_code == 200 and r.json()["entrada_usd"] is None
    assert len(tabelas.pedidos) == 2, "não fica batendo na porta a cada tecla"


@pytest.mark.parametrize("lixo", [b"<html>", b"[]", b'{"google": 3}', b'{"google": {"models": {"a": 7}}}'])
def test_tabela_estragada_nao_derruba_a_outra(tabelas, lixo):
    tabelas.respostas["/dev"] = lixo
    assert precos.garantir("gemini", "gemini-novo")["fonte"] == "LiteLLM"


def test_arquivo_guardado_estragado(tabelas):
    precos._arquivo().parent.mkdir(parents=True, exist_ok=True)
    for lixo in ("{", "[]", '{"modelos": 3}'):
        precos._arquivo().write_text(lixo)
        assert precos.achar("gemini", "gemini-novo") is None
    assert precos.garantir("gemini", "gemini-novo")


def test_desligado_ou_modelo_local_nao_usa_a_internet(tabelas, monkeypatch):
    assert precos.garantir("compativel", "llama") is None
    monkeypatch.setenv("VERUM_BUSCAR_PRECOS", "false")
    config.cache_clear()
    assert precos.garantir("gemini", "gemini-novo") is None
    assert tabelas.pedidos == []
