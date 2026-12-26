from __future__ import annotations

from verum.chaves import Credencial
from verum.nucleo.esquema import para_transporte
from verum.nucleo.instrucoes import esquema_no_texto
from verum.provedores.base import (
    TEMPO_LIMITE,
    ErroDoProvedor,
    Pedido,
    Resposta,
    cobrados,
    ler_json,
    pdf_em_base64,
)

SAIDA_MAXIMA = 64_000


def _cliente(c: Credencial):
    from anthropic import Anthropic

    return Anthropic(api_key=c.chave, base_url=c.url or None, timeout=TEMPO_LIMITE, max_retries=1)


def _conteudo(p: Pedido):
    if not p.arquivo:
        return p.mensagem
    return [
        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                        "data": pdf_em_base64(p.arquivo, paginas_maximas=600)}},
        {"type": "text", "text": p.mensagem},
    ]


def chamar(p: Pedido, c: Credencial) -> Resposta:
    # sem null: a Anthropic limita a 16 os campos com união de tipos
    esquema = para_transporte(p.esquema, nulos=False)
    sistema = p.sistema
    saida: dict = {}
    if p.livre:
        sistema += esquema_no_texto(esquema)
    else:
        saida["format"] = {"type": "json_schema", "schema": esquema}
    if p.esforco:
        saida["effort"] = p.esforco
    extra = {"output_config": saida} if saida else {}
    with _cliente(c).messages.stream(
        model=p.modelo,
        max_tokens=SAIDA_MAXIMA,
        system=sistema,
        messages=[{"role": "user", "content": _conteudo(p)}],
        **extra,
    ) as fluxo:
        r = fluxo.get_final_message()
    u = r.usage
    entrada = u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
    with cobrados(entrada, u.output_tokens):
        if r.stop_reason == "refusal":
            raise ErroDoProvedor("recusa", "O modelo se recusou a ler este documento.")
        if r.stop_reason == "max_tokens":
            raise ErroDoProvedor("grande", "A resposta passou do tamanho máximo do modelo.")
        if r.stop_reason == "model_context_window_exceeded":
            raise ErroDoProvedor("grande", "O documento não coube na janela do modelo.")
        texto = "".join(b.text for b in r.content if b.type == "text")
        return Resposta(ler_json(texto), entrada, u.output_tokens)


def listar(c: Credencial) -> list[str]:
    return sorted(m.id for m in _cliente(c).models.list(limit=100))
