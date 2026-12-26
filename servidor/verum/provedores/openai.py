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
    from openai import OpenAI

    return OpenAI(api_key=c.chave, base_url=c.url or None, timeout=TEMPO_LIMITE, max_retries=1)


def _entrada(p: Pedido):
    if not p.arquivo:
        return p.mensagem
    # sem o nome do arquivo, que pode trazer o nome de alguém
    pdf = {"type": "input_file", "filename": "documento.pdf",
           "file_data": f"data:application/pdf;base64,{pdf_em_base64(p.arquivo)}"}
    return [{"role": "user", "content": [pdf, {"type": "input_text", "text": p.mensagem}]}]


def chamar(p: Pedido, c: Credencial) -> Resposta:
    esquema = para_transporte(p.esquema)
    extra: dict = {}
    sistema = p.sistema
    if p.livre:
        sistema += esquema_no_texto(esquema)
        extra["text"] = {"format": {"type": "json_object"}}
    else:
        extra["text"] = {
            "format": {"type": "json_schema", "name": "extracao", "schema": esquema, "strict": True}
        }
    if p.esforco:
        extra["reasoning"] = {"effort": p.esforco}
    r = _cliente(c).responses.create(
        model=p.modelo,
        instructions=sistema,
        input=_entrada(p),
        store=False,  # o documento não fica guardado no painel da OpenAI
        **extra,
    )
    uso = r.usage
    with cobrados(uso and uso.input_tokens, uso and uso.output_tokens):
        for item in r.output:
            for parte in getattr(item, "content", None) or []:
                if getattr(parte, "type", "") == "refusal":
                    raise ErroDoProvedor("recusa", f"O modelo se recusou a responder: {parte.refusal[:200]}")
        if r.status == "incomplete":
            motivo = getattr(r.incomplete_details, "reason", "")
            if motivo == "content_filter":
                raise ErroDoProvedor("recusa", "O filtro de conteúdo da OpenAI barrou a resposta.")
            raise ErroDoProvedor("grande", "A resposta passou do tamanho máximo do modelo.")
        return Resposta(
            ler_json(r.output_text), uso.input_tokens if uso else 0, uso.output_tokens if uso else 0
        )


def listar(c: Credencial) -> list[str]:
    fora = ("audio", "image", "tts", "whisper", "embedding", "moderation", "realtime", "dall", "sora",
            "transcribe", "search", "live", "babbage", "davinci", "instruct")
    ids = [m.id for m in _cliente(c).models.list()]
    return sorted(i for i in ids if not any(f in i for f in fora))
