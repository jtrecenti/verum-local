"""Os provedores de IA. ``chamar`` é a única porta de entrada."""

from __future__ import annotations

from verum import chaves
from verum.provedores import anthropic, compativel, demonstracao, gemini, openai
from verum.provedores.base import ErroDoProvedor, Pedido, Resposta, traduzir

ADAPTADORES = {
    "openai": openai,
    "anthropic": anthropic,
    "gemini": gemini,
    "compativel": compativel,
    "demo": demonstracao,
}
NOMES = {
    "openai": "OpenAI",
    "anthropic": "Anthropic (Claude)",
    "gemini": "Google Gemini",
    "compativel": "Servidor compatível (Ollama, LM Studio, OpenRouter)",
    "demo": "Demonstração (simulado, não é IA)",
}


def disponivel(provedor: str) -> bool:
    if provedor == "demo":
        return True
    c = chaves.credencial(provedor)
    return bool(c.url) if provedor == "compativel" else bool(c.chave)


def chamar(provedor: str, pedido: Pedido) -> Resposta:
    if provedor not in ADAPTADORES:
        raise ErroDoProvedor("configuracao", f"Provedor desconhecido: {provedor}.")
    credencial = chaves.credencial(provedor)
    if not disponivel(provedor):
        raise ErroDoProvedor(
            "chave", f"Falta configurar {NOMES[provedor]}. Abra Configurações > Chaves de API."
        )
    try:
        return ADAPTADORES[provedor].chamar(pedido, credencial)
    except ErroDoProvedor:
        raise
    except Exception as e:
        raise traduzir(e, NOMES[provedor]) from e


def listar_modelos(provedor: str) -> list[str]:
    """Os modelos que a chave enxerga. Também serve para testar a chave sem gastar."""
    credencial = chaves.credencial(provedor)
    if not disponivel(provedor):
        raise ErroDoProvedor("chave", "Nenhuma chave configurada.")
    try:
        return ADAPTADORES[provedor].listar(credencial)
    except ErroDoProvedor:
        raise
    except Exception as e:
        raise traduzir(e, NOMES[provedor]) from e


__all__ = ["ADAPTADORES", "NOMES", "ErroDoProvedor", "Pedido", "Resposta", "chamar",
           "disponivel", "listar_modelos"]
