"""Configuração por variável de ambiente (prefixo ``VERUM_``)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parent


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VERUM_", extra="ignore")

    dados: Path = Path("verum-dados")
    """Tudo que a pessoa produz: banco, PDFs e cópias de segurança."""

    segredos: Path = Path(".verum-segredos")
    """Chaves de API. Fora de ``dados`` de propósito: a pasta de dados é a que se copia
    para o pendrive, manda para a colega e põe na nuvem."""

    host: str = "127.0.0.1"
    porta: int = 8321

    hosts: str = ""
    """Nomes de host extras aceitos, separados por vírgula. Vazio: só esta máquina."""

    interface: Path = RAIZ.parent.parent / "interface" / "dist"
    copias_automaticas: int = 14
    tesseract: str = "tesseract"
    compativel_url: str = ""
    compativel_chave: str = ""
    no_docker: bool = False

    buscar_precos: bool = True
    """Baixar a tabela pública de preços quando aparece um modelo desconhecido."""

    precos_urls: str = (
        "https://models.dev/api.json "
        "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"
    )

    @property
    def hosts_aceitos(self) -> set[str]:
        extras = {h.strip().lower() for h in self.hosts.split(",") if h.strip()}
        return {"localhost", "127.0.0.1", "::1"} | extras


@lru_cache
def config() -> Config:
    return Config()


def nucleos() -> int:
    return len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 2
