"""Uma extração: dicionário + texto + modelo -> dados conferidos. Não toca no banco."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from verum import catalogo, provedores
from verum.nucleo import citacao, esquema, instrucoes
from verum.nucleo.corte import CARACTERES_POR_TOKEN, cortar
from verum.provedores import ErroDoProvedor, Pedido

log = logging.getLogger(__name__)
RESERVA = 4_000


DIGITALIZADOS = ("ocr", "misto", "ocr_alheio", "sem_ocr")


def vai_original(envio: str, provedor: str, origem_texto: str) -> bool:
    """O modelo recebe o PDF, ou o texto lido neste computador?"""
    if provedor == "demo":  # não enxerga: só procura rótulos no texto
        return False
    return envio == "original" or (envio == "digitalizados" and origem_texto in DIGITALIZADOS)


@dataclass
class Resultado:
    saida: dict[str, Any] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)
    leituras: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    custo_usd: float | None = 0.0
    caracteres_usados: int = 0
    caracteres_totais: int = 0
    segundos: float = 0


@dataclass
class Parcial:
    """O que uma tentativa interrompida já leu, para a próxima não pagar de novo."""

    resultado: Resultado = field(default_factory=Resultado)
    lidos: dict[tuple[str, ...], dict[str, Any]] = field(default_factory=dict)


def extrair(
    dicionario: dict, texto: str, *, provedor: str, modelo: str, esforco: str = "low",
    precos: dict | None = None, janelas: dict | None = None,
    ao_pagar: Callable[[int, int], None] = lambda entrada, saida: None,
    parcial: Parcial | None = None, arquivo: Path | None = None,
) -> Resultado:
    """Com ``arquivo``, o modelo lê o PDF, e ``texto`` só serve para conferir as citações.

    ``ao_pagar`` recebe os tokens de cada resposta cobrada, inclusive a que não serviu."""
    inicio = time.monotonic()
    parcial = parcial or Parcial()
    r = parcial.resultado
    r.caracteres_totais = len(texto)
    r.caracteres_usados = min(r.caracteres_usados or len(texto), len(texto))
    janela = catalogo.janela(provedor, modelo, janelas)

    def ler(parte: dict, *, livre: bool = False) -> dict:
        quais = tuple(parte.get("properties") or ())
        if quais in parcial.lidos:
            return parcial.lidos[quais]
        reserva = RESERVA + int(esquema.tamanho(esquema.para_transporte(parte)) / CARACTERES_POR_TOKEN)
        if arquivo:
            sistema, mensagem = instrucoes.SISTEMA_ORIGINAL, instrucoes.PEDIDO_DO_ORIGINAL
        else:
            corte = cortar(texto, janela=janela, reserva=reserva)
            r.caracteres_usados = min(r.caracteres_usados, corte.usados)
            sistema, mensagem = instrucoes.SISTEMA, instrucoes.mensagem_do_documento(corte.texto)
        pedido = Pedido(modelo=modelo, sistema=sistema, mensagem=mensagem, esquema=parte,
                        esforco=esforco, livre=livre, arquivo=arquivo)
        try:
            resposta = _com_esforco_opcional(provedor, pedido)
        except ErroDoProvedor as e:
            if any(e.tokens):
                ao_pagar(*e.tokens)
            if arquivo and e.tipo == "configuracao":
                raise ErroDoProvedor("configuracao", f"{e.mensagem} O modelo pode não aceitar PDF: "
                                     "tente outro, ou a leitura por texto, em Configurações.") from e
            if e.tipo != "complexidade" or livre:
                raise
            # o provedor não engoliu o dicionário: primeiro em pedaços, e o pedaço que
            # ainda assim não passar vai sem saída estruturada
            blocos = list(parte.get("properties") or {})
            log.info("esquema recusado por %s; tentando de outro jeito", provedor)
            if len(blocos) > 1:
                meio = len(blocos) // 2
                junto: dict[str, Any] = {}
                for nomes in (blocos[:meio], blocos[meio:]):
                    junto |= ler({**parte, "properties": {n: parte["properties"][n] for n in nomes}})
                return junto
            return ler(parte, livre=True)
        ao_pagar(resposta.tokens_entrada, resposta.tokens_saida)
        r.leituras += 1
        r.tokens_entrada += resposta.tokens_entrada
        r.tokens_saida += resposta.tokens_saida
        r.avisos += resposta.avisos
        preco = catalogo.custo(
            provedor, modelo, resposta.tokens_entrada, resposta.tokens_saida, precos=precos
        )
        r.custo_usd = None if preco is None or r.custo_usd is None else r.custo_usd + preco
        dados, avisos = esquema.normalizar(parte, resposta.dados)
        r.avisos += avisos
        parcial.lidos[quais] = dados
        return dados

    juntos: dict[str, Any] = {}
    for parte in esquema.repartir(dicionario, esquema.LIMITE_POR_LEITURA.get(provedor)):
        juntos |= ler(parte)
    # na ordem do dicionário, qualquer que tenha sido a ordem das leituras
    r.saida = {n: juntos.get(n) for n in dicionario["properties"] if n in juntos}
    citacao.conferir_saida(r.saida, texto, original=arquivo is not None)
    if r.caracteres_usados < r.caracteres_totais:
        pct = 100 * r.caracteres_usados / r.caracteres_totais
        r.avisos.insert(
            0, f"O documento não coube na janela do modelo: só os primeiros {pct:.0f}% foram lidos."
        )
    r.segundos = round(time.monotonic() - inicio, 1)
    return r


def _com_esforco_opcional(provedor: str, pedido: Pedido) -> provedores.Resposta:
    """Modelo que não raciocina recusa o ajuste de esforço. Nesse caso, vai sem."""
    try:
        return provedores.chamar(provedor, pedido)
    except ErroDoProvedor as e:
        texto = e.mensagem.lower()
        if pedido.esforco and e.tipo in ("configuracao", "complexidade") and any(
            p in texto for p in ("effort", "reasoning", "thinking")
        ):
            return provedores.chamar(provedor, replace(pedido, esforco=""))
        raise


TOKENS_POR_PAGINA = {"openai": 3_500, "anthropic": 5_000, "gemini": 1_500, "compativel": 3_000}
"""PDF original, para cima: imagem da página mais o texto que houver nela."""


def estimar_tokens(dicionario: dict, caracteres: int, provedor: str, *, paginas: int = 0) -> tuple[int, int]:
    """Entrada e saída esperadas, arredondadas para cima. Com ``paginas``, é o PDF que vai."""
    leituras = esquema.leituras_por_documento(dicionario, provedor)
    tamanho = esquema.tamanho(esquema.para_transporte(dicionario))
    lido = paginas * TOKENS_POR_PAGINA.get(provedor, 5_000) if paginas else caracteres / CARACTERES_POR_TOKEN
    entrada = int(leituras * (lido + 600) + tamanho / CARACTERES_POR_TOKEN)
    explicadas = tamanho and str(dicionario).count("__explicacao")
    saida = 1_000 * leituras + 30 * len(esquema.variaveis(dicionario)) + 80 * explicadas
    return entrada, saida
