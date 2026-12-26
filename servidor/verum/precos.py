"""Preço e janela de modelos fora do catálogo, buscados em tabelas públicas.

Nenhum provedor devolve o preço pela chave de API. Quem mantém isso em dia são duas
tabelas abertas, e o Verum baixa as duas quando aparece um modelo que ele não conhece.
O pedido é um GET sem nada da pessoa: nem chave, nem nome do modelo. O catálogo, que foi
conferido na página oficial, continua valendo na frente.
"""

from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
from datetime import date

import httpx

from verum import armazenamento
from verum.config import config

log = logging.getLogger("verum")

PROVEDORES = {"openai": "openai", "anthropic": "anthropic", "google": "gemini"}
VALE_POR = 24 * 3600
ESPERA_APOS_FALHA = 600
TAMANHO_MAXIMO = 60_000_000
_DATA_NO_NOME = re.compile(r"-(\d{4}-\d{2}-\d{2}|\d{8})$")
_ACIMA = re.compile(r"^input_cost_per_token_above_(\d+)k_tokens$")

_trava = threading.Lock()
_memoria: tuple[object, dict] | None = None
_ultima_tentativa = -math.inf


def _arquivo():
    return armazenamento.raiz() / "precos.json"


def _guardada() -> dict:
    """``{"em": "AAAA-MM-DD", "modelos": {"gemini:x": {...}}}``, ou vazio."""
    global _memoria
    try:
        s = _arquivo().stat()
        marca = (str(_arquivo()), s.st_mtime_ns, s.st_size)
        if _memoria is None or _memoria[0] != marca:
            lido = json.loads(_arquivo().read_text())
            if not isinstance(lido.get("modelos"), dict):
                raise ValueError("sem modelos")
            _memoria = (marca, lido)
        return _memoria[1]
    except (OSError, ValueError, AttributeError):
        return {}


def achar(provedor: str, modelo: str) -> dict | None:
    """O que a tabela guardada sabe. Não usa a internet."""
    modelos = _guardada().get("modelos", {})
    return modelos.get(f"{provedor}:{modelo}") or modelos.get(
        f"{provedor}:{_DATA_NO_NOME.sub('', modelo)}")


def conferido_em() -> str:
    return _guardada().get("em", "")


def _numero(x: object) -> float | None:
    certo = isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x) and x >= 0
    return float(x) if certo else None


def _linha(faixas: list[tuple], janela: object, resposta: object, fonte: str) -> dict | None:
    limpas = []
    for acima, entrada, saida in faixas:
        e, s = _numero(entrada), _numero(saida)
        if e is None or s is None:
            return None  # preço pela metade é pior que nenhum: erraria a conta calado
        limpas.append([int(acima), round(e, 6), round(s, 6)])
    # zero nestas tabelas quer dizer "não sei", e de graça desligaria o teto
    if not limpas or not limpas[0][1] or not limpas[0][2]:
        return None
    total, saida = _numero(janela) or 0, _numero(resposta) or 0
    livre = int(min(total - saida, total * 0.95) if saida < total / 2 else total * 0.8)
    return {"faixas": limpas, "janela": livre if livre >= 2_000 else None, "fonte": fonte}


def _do_models_dev(tabela: dict) -> dict:
    saida = {}
    for deles, nosso in PROVEDORES.items():
        for id_, m in tabela[deles]["models"].items():
            custo, limite = m.get("cost") or {}, m.get("limit") or {}
            faixas = [(0, custo.get("input"), custo.get("output"))]
            faixas += [(t["tier"]["size"], t.get("input"), t.get("output"))
                       for t in custo.get("tiers") or [] if t["tier"].get("type") == "context"]
            linha = _linha(faixas, limite.get("context"), limite.get("output"), "models.dev")
            if linha:
                saida[f"{nosso}:{id_}"] = linha
    return saida


def _do_litellm(tabela: dict) -> dict:
    saida = {}
    for id_, m in tabela.items():
        if not isinstance(m, dict):
            continue
        original = tabela.get(m.get("alias_of", ""), m)  # nome alternativo do mesmo modelo
        provedor = original.get("litellm_provider")
        nome = id_.removeprefix("gemini/")
        if provedor not in PROVEDORES.values() or "/" in nome:
            continue
        milhao = lambda x: None if _numero(x) is None else x * 1e6  # noqa: E731
        faixas = [(0, milhao(original.get("input_cost_per_token")), milhao(original.get("output_cost_per_token")))]
        for campo in original:
            if acima := _ACIMA.match(campo):
                faixas.append((int(acima[1]) * 1000, milhao(original[campo]),
                               milhao(original.get(campo.replace("input", "output", 1)))))
        linha = _linha(faixas, original.get("max_input_tokens"), 0, "LiteLLM")
        if linha:
            saida[f"{provedor}:{nome}"] = linha
    return saida


def _baixar(url: str) -> dict:
    with httpx.stream("GET", url, timeout=15, follow_redirects=True) as r:
        r.raise_for_status()
        corpo = bytearray()
        for pedaco in r.iter_bytes():
            corpo += pedaco
            if len(corpo) > TAMANHO_MAXIMO:
                raise ValueError("tabela grande demais")
    tabela = json.loads(corpo)
    return _do_models_dev(tabela) if "models" in tabela.get("google", {}) else _do_litellm(tabela)


def garantir(provedor: str, modelo: str) -> dict | None:
    """O preço do modelo, indo à internet se preciso. Sem rede, fica como estava."""
    global _ultima_tentativa
    if provedor not in PROVEDORES.values() or not modelo:
        return None

    def velha() -> bool:
        try:
            return time.time() - _arquivo().stat().st_mtime > VALE_POR
        except OSError:
            return True

    if not config().buscar_precos or (achar(provedor, modelo) and not velha()):
        return achar(provedor, modelo)
    with _trava:
        if achar(provedor, modelo) and not velha():
            return achar(provedor, modelo)  # outro pedido buscou enquanto este esperava
        if time.monotonic() - _ultima_tentativa < ESPERA_APOS_FALHA:
            return achar(provedor, modelo)
        _ultima_tentativa = time.monotonic()
        novos: dict = {}
        for url in config().precos_urls.split():
            try:
                novos = _baixar(url) | novos  # a primeira fonte vale na frente
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
                log.warning("Não consegui ler a tabela de preços %s: %s", url, type(e).__name__)
        if novos:
            tudo = {"em": date.today().isoformat(), "modelos": _guardada().get("modelos", {}) | novos}
            try:
                armazenamento.gravar(_arquivo(), json.dumps(tudo).encode())
            except OSError as e:
                log.warning("Não consegui guardar a tabela de preços: %s", e)
    return achar(provedor, modelo)
