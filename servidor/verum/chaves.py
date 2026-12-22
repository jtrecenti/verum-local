"""As chaves de API da pessoa (BYOK).

Ficam num arquivo só delas, fora da pasta de dados, legível só pelo dono. A API
nunca devolve uma chave: o que sai daqui para a tela são os quatro últimos
caracteres. Variável de ambiente vence o arquivo, para quem prefere não gravar.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path

from verum import armazenamento
from verum.config import config

VARIAVEIS = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "compativel": "VERUM_COMPATIVEL_CHAVE",
}
_trava = threading.Lock()


@dataclass(frozen=True)
class Credencial:
    chave: str = ""
    url: str = ""
    origem: str = ""
    """ambiente, arquivo ou vazio"""


def _arquivo() -> Path:
    return config().segredos / "chaves.json"


def _ler() -> dict[str, dict[str, str]]:
    try:
        return json.loads(_arquivo().read_text())
    except (FileNotFoundError, ValueError):
        return {}


def credencial(provedor: str) -> Credencial:
    guardada = _ler().get(provedor) or {}
    ambiente = os.environ.get(VARIAVEIS.get(provedor, ""), "").strip()
    url = guardada.get("url", "")
    if provedor == "compativel" and os.environ.get("VERUM_COMPATIVEL_URL", "").strip():
        return Credencial(ambiente, os.environ["VERUM_COMPATIVEL_URL"].strip(), "ambiente")
    if ambiente:
        return Credencial(ambiente, url, "ambiente")
    if guardada:
        return Credencial(guardada.get("chave", ""), url, "arquivo")
    return Credencial()


def guardar(provedor: str, chave: str | None, url: str = "") -> None:
    if provedor not in VARIAVEIS:
        raise ValueError("Provedor desconhecido.")
    with _trava:
        todas = _ler()
        if chave is None and not url:
            todas.pop(provedor, None)
        else:
            # colar do navegador costuma trazer quebra de linha e espaço junto
            limpa = "".join((chave or "").split())
            todas[provedor] = {"chave": limpa, "url": url.strip().rstrip("/")}
        config().segredos.mkdir(parents=True, exist_ok=True, mode=0o700)
        armazenamento.gravar(_arquivo(), json.dumps(todas).encode(), modo=0o600)


def resumo(provedor: str) -> dict:
    c = credencial(provedor)
    return {
        "configurada": bool(c.chave or c.url),
        "origem": c.origem,
        "final": c.chave[-4:] if len(c.chave) >= 12 else "",
        "url": c.url,
        "variavel": VARIAVEIS[provedor],
    }


def esconder(texto: str) -> str:
    """Tira qualquer chave conhecida de uma mensagem de erro antes de guardar ou mostrar."""
    for provedor in VARIAVEIS:
        chave = credencial(provedor).chave
        if len(chave) >= 8:
            texto = texto.replace(chave, "[chave]")
    return texto
