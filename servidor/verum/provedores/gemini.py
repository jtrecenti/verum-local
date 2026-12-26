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


def _cliente(c: Credencial):
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=c.chave,
        http_options=types.HttpOptions(timeout=int(TEMPO_LIMITE * 1000), base_url=c.url or None),
    )


def _conteudo(p: Pedido):
    if not p.arquivo:
        return p.mensagem
    pdf = {"mime_type": "application/pdf", "data": pdf_em_base64(p.arquivo, paginas_maximas=1000)}
    return [{"role": "user", "parts": [{"inline_data": pdf}, {"text": p.mensagem}]}]


def chamar(p: Pedido, c: Credencial) -> Resposta:
    esquema = para_transporte(p.esquema)
    config: dict = {"response_mime_type": "application/json", "system_instruction": p.sistema}
    if p.livre:
        config["system_instruction"] += esquema_no_texto(esquema)
    else:
        config["response_json_schema"] = esquema
    if p.esforco:
        config["thinking_config"] = {
            "thinking_level": p.esforco if p.esforco in ("low", "medium", "high") else "high"
        }
    # o cliente precisa de um nome: solto numa expressão, o coletor de lixo o fecha
    # no meio da chamada
    cliente = _cliente(c)
    r = cliente.models.generate_content(model=p.modelo, contents=_conteudo(p), config=config)
    u = r.usage_metadata
    entrada = (u.prompt_token_count or 0) if u else 0
    saida = ((u.candidates_token_count or 0) + (u.thoughts_token_count or 0)) if u else 0
    with cobrados(entrada, saida):
        if not r.candidates:
            raise ErroDoProvedor("recusa", "O filtro do Gemini barrou este documento.")
        fim = getattr(r.candidates[0].finish_reason, "name", "") or ""
        if fim == "MAX_TOKENS":
            raise ErroDoProvedor("grande", "A resposta passou do tamanho máximo do modelo.")
        if fim in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"):
            raise ErroDoProvedor("recusa", f"O filtro do Gemini barrou a resposta ({fim}).")
        return Resposta(ler_json(r.text or ""), entrada, saida)


def listar(c: Credencial) -> list[str]:
    cliente = _cliente(c)
    fora = ("embedding", "image", "tts", "audio", "live", "veo", "imagen", "aqa", "robotics", "computer")
    return sorted(
        nome
        for m in cliente.models.list()
        if "generateContent" in (m.supported_actions or [])
        and (nome := (m.name or "").removeprefix("models/"))
        and not any(f in nome for f in fora)
    )
