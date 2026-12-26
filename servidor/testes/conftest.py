import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from verum import banco, chaves
from verum.config import config

EXEMPLOS = Path(__file__).parent.parent / "verum" / "exemplos"


@pytest.fixture
def pastas(tmp_path, monkeypatch):
    """Pastas novas por teste. Nenhuma chave de verdade chega aqui."""
    for nome in [*chaves.VARIAVEIS.values(), "VERUM_COMPATIVEL_URL"]:
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("VERUM_DADOS", str(tmp_path / "dados"))
    monkeypatch.setenv("VERUM_SEGREDOS", str(tmp_path / "segredos"))
    monkeypatch.setenv("VERUM_BUSCAR_PRECOS", "false")  # teste não usa a internet
    config.cache_clear()
    banco.esquecer_engine()
    yield tmp_path
    banco.esquecer_engine()
    config.cache_clear()


@pytest.fixture
def ligar(pastas):
    """Liga o servidor. Chamar duas vezes no mesmo teste imita desligar e ligar."""
    from verum.app import criar_app

    def _ligar():
        return TestClient(criar_app(), base_url="http://localhost")

    return _ligar


@pytest.fixture
def api(ligar):
    with ligar() as c:
        yield c


def esperar(api, limite=60):
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if api.get("/api/fila").json()["parada"]:
            return
        time.sleep(0.05)
    raise AssertionError("a fila não esvaziou")


@pytest.fixture
def com_exemplos(api):
    """Tema de exemplo com os 5 documentos lidos e extraídos pelo provedor de demonstração."""
    tema = api.post("/api/exemplos").json()["tema_id"]
    r = api.post("/api/lotes", json={"tema_id": tema})
    assert r.status_code == 202, r.text
    esperar(api)
    return api, tema


@pytest.fixture
def modelo_falso(pastas):
    """Um servidor compatível com a OpenAI que responde o que o teste mandar."""
    respostas: list = []
    pedidos: list = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): ...

        def do_GET(self):
            self._mandar(200, {"object": "list", "data": [{"id": "falso", "object": "model"}]}, {})

        def do_POST(self):
            corpo = json.loads(self.rfile.read(int(self.headers["content-length"])))
            pedidos.append({"rota": self.path, "cabecalhos": dict(self.headers), "corpo": corpo})
            r = respostas.pop(0) if len(respostas) > 1 else respostas[0]
            codigo, dados, cab = (*r, {})[:3] if isinstance(r, tuple) else (200, r, {})
            if codigo == 200:
                conteudo = dados if isinstance(dados, str) else json.dumps(dados)
                dados = {
                    "id": "x", "object": "chat.completion", "created": 0, "model": "falso",
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": conteudo}}],
                    "usage": {"prompt_tokens": 1000, "completion_tokens": 100, "total_tokens": 1100},
                }
            else:
                dados = {"error": {"message": dados}}
            self._mandar(codigo, dados, cab)

        def _mandar(self, codigo, dados, cab):
            b = json.dumps(dados).encode()
            self.send_response(codigo)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(b)))
            for k, v in cab.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b)

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    s.url = f"http://127.0.0.1:{s.server_port}/v1"
    s.respostas, s.pedidos = respostas, pedidos
    yield s
    s.shutdown()
