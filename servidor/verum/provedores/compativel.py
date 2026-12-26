"""Qualquer servidor que fale a API da OpenAI: Ollama, LM Studio, vLLM, OpenRouter.

É o caminho para usar o Verum sem mandar documento nenhum para fora da máquina.
"""

from __future__ import annotations

import base64

from verum import texto
from verum.chaves import Credencial
from verum.nucleo.esquema import para_transporte
from verum.nucleo.instrucoes import esquema_no_texto
from verum.provedores.base import (
    TEMPO_LIMITE,
    ErroDoProvedor,
    Pedido,
    Resposta,
    cobrados,
    conferir_paginas,
    ler_json,
)


def _cliente(c: Credencial):
    from openai import OpenAI

    return OpenAI(api_key=c.chave or "sem-chave", base_url=c.url, timeout=TEMPO_LIMITE, max_retries=1)


def _conteudo(p: Pedido):
    """Estes servidores não leem PDF, e os modelos com visão leem imagem: vai uma por página."""
    if not p.arquivo:
        return p.mensagem
    partes: list[dict] = []
    for i in range(conferir_paginas(p.arquivo, 50)):
        foto = base64.b64encode(texto.desenhar(p.arquivo, i, largura=1400, formato="JPEG")).decode()
        partes += [{"type": "text", "text": f"Página {i + 1}:"},
                   {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{foto}"}}]
    return [*partes, {"type": "text", "text": p.mensagem}]


def chamar(p: Pedido, c: Credencial) -> Resposta:
    esquema = para_transporte(p.esquema)
    # modelo pequeno se perde menos com o esquema também escrito, mesmo com saída estruturada
    sistema = p.sistema + esquema_no_texto(esquema)
    extra: dict = {}
    if not p.livre:
        extra["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "extracao", "schema": esquema, "strict": True},
        }
    r = _cliente(c).chat.completions.create(
        model=p.modelo,
        messages=[{"role": "system", "content": sistema}, {"role": "user", "content": _conteudo(p)}],
        **extra,
    )
    with cobrados(r.usage and r.usage.prompt_tokens, r.usage and r.usage.completion_tokens):
        if not r.choices:
            raise ErroDoProvedor("resposta", "O servidor devolveu uma resposta vazia.")
        if r.choices[0].finish_reason == "length":
            raise ErroDoProvedor(
                "grande", "O modelo parou no meio da resposta. Aumente a janela de contexto do servidor."
            )
        entrada = r.usage.prompt_tokens if r.usage else 0
        avisos = []
        # O Ollama corta em silêncio o que passa da janela (4 mil tokens de fábrica). Nenhum
        # idioma chega a 9 caracteres por token, então isto só pode ser corte.
        enviados = len(sistema) + len(p.mensagem)
        if entrada and enviados / entrada > 9:
            avisos.append(
                f"O servidor leu só {entrada:,} tokens: o documento foi cortado. "
                "Aumente a janela de contexto (no Ollama, OLLAMA_CONTEXT_LENGTH)."
            )
        return Resposta(
            ler_json(r.choices[0].message.content or ""), entrada,
            r.usage.completion_tokens if r.usage else 0, avisos,
        )


def listar(c: Credencial) -> list[str]:
    return sorted(m.id for m in _cliente(c).models.list())
