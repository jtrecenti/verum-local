"""A fila de trabalho: ler o texto dos PDFs e chamar os modelos.

Threads no mesmo processo do servidor, com a fila guardada no banco. Um Celery ou um
Redis seriam mais uma coisa para instalar e quebrar, e aqui só há uma pessoa usando.
O que estava pela metade quando o computador desligou volta para a fila ao ligar.
"""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from verum import armazenamento, banco, catalogo, copias, preferencias, texto
from verum.config import nucleos
from verum.extrair import extrair
from verum.modelos import Avaliacao, Documento, Extracao, Lote, Tarefa, agora
from verum.nucleo.revisao import achatar, derivar
from verum.provedores import ErroDoProvedor
from verum.provedores.base import PARA_O_LOTE, TENTA_DE_NOVO

log = logging.getLogger(__name__)
TENTATIVAS = 6
ABERTAS = ("pendente", "rodando")


def gasto_do_mes(s: Session) -> float:
    hoje = datetime.now().astimezone()
    inicio = hoje.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    return s.scalar(
        select(func.coalesce(func.sum(Extracao.custo_usd), 0.0)).where(Extracao.criado_em >= inicio)
    )


def interromper(s: Session, lote_id: int, motivo: str) -> None:
    """Cancela o que falta do lote. O que já está com o modelo termina e é aproveitado."""
    s.execute(
        update(Tarefa)
        .where(Tarefa.lote_id == lote_id, Tarefa.estado == "pendente")
        .values(estado="cancelada", erro=motivo, terminado_em=agora())
    )
    s.execute(update(Lote).where(Lote.id == lote_id).values(interrompido=motivo))


class Fila:
    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._parar = threading.Event()
        self._threads: list[threading.Thread] = []
        self._extraindo = 0
        self._local = threading.local()

    def _tarefa(self, s: Session, id_: int) -> Tarefa | None:
        """A tarefa em que esta thread trabalha, ou None se ela não existe mais."""
        return s.get(Tarefa, id_) if self._local.epoca == banco.epoca else None

    # ---------------------------------------------------------------- vida
    def ligar(self) -> None:
        self._parar.clear()
        self.retomar()
        # OCR já usa vários núcleos por documento
        self._abrir("texto", 1 if nucleos() < 4 else 2, self._ler_texto)
        self._abrir("extracao", 16, self._extrair)
        t = threading.Thread(target=self._faxina, name="verum-faxina", daemon=True)
        t.start()
        self._threads.append(t)

    def retomar(self) -> None:
        """Devolve à fila o que ficou pela metade."""
        with banco.escrever() as s:
            s.execute(update(Tarefa).where(Tarefa.estado == "rodando").values(estado="pendente"))
            s.execute(
                update(Documento)
                .where(Documento.situacao_texto == "lendo")
                .values(situacao_texto="aguardando")
            )
        self.acordar()

    def _abrir(self, tipo: str, quantas: int, fazer) -> None:
        for n in range(quantas):
            t = threading.Thread(
                target=self._trabalhar, args=(tipo, fazer), name=f"verum-{tipo}-{n}", daemon=True
            )
            t.start()
            self._threads.append(t)

    def desligar(self, espera: float = 8) -> None:
        self._parar.set()
        self.acordar()
        for t in self._threads:
            t.join(timeout=espera / max(len(self._threads), 1))
        self._threads.clear()

    def acordar(self) -> None:
        with self._cond:
            self._cond.notify_all()

    def _faxina(self) -> None:
        while not self._parar.is_set():
            try:
                copias.fazer_se_preciso()
                armazenamento.esvaziar_lixeira()
            except Exception:
                log.exception("a cópia automática falhou")
            self._parar.wait(3600)

    # ---------------------------------------------------------------- laço
    def _trabalhar(self, tipo: str, fazer) -> None:
        while not self._parar.is_set():
            id_ = None
            self._local.epoca = banco.epoca
            try:
                id_ = self._pegar(tipo)
                if id_ is not None:
                    fazer(id_)
            except Exception as e:
                log.exception("a tarefa %s falhou", id_)
                if id_ is not None:
                    self._terminar_mal(id_, f"Erro inesperado: {type(e).__name__}: {e}")
            finally:
                if id_ is not None and tipo == "extracao":
                    with self._cond:
                        self._extraindo -= 1
                        self._cond.notify_all()
            if id_ is None:
                with self._cond:
                    self._cond.wait(timeout=2)

    def _pegar(self, tipo: str) -> int | None:
        with banco.ler() as s:
            consulta = self._proxima(tipo)
            if s.scalar(consulta) is None:
                return None
            limite = preferencias.todas(s)["paralelismo"]
        if tipo == "extracao":
            with self._cond:
                if self._extraindo >= limite:
                    return None
                self._extraindo += 1
        achada = None
        try:
            with banco.escrever() as s:
                achada = s.scalar(consulta)
                if achada is not None:
                    s.execute(
                        update(Tarefa).where(Tarefa.id == achada).values(
                            estado="rodando", iniciado_em=agora(), tentativas=Tarefa.tentativas + 1
                        )
                    )
        finally:
            if achada is None and tipo == "extracao":
                with self._cond:
                    self._extraindo -= 1
        return achada

    @staticmethod
    def _proxima(tipo: str):
        q = (
            select(Tarefa.id).join(Documento)
            .where(Tarefa.tipo == tipo, Tarefa.estado == "pendente", Tarefa.tentar_apos <= agora())
            .order_by(Tarefa.id).limit(1)
        )
        # quem pediu extração antes de o texto ficar pronto só espera a vez
        return q.where(Documento.situacao_texto == "pronto") if tipo == "extracao" else q

    def _terminar_mal(self, id_: int, mensagem: str) -> None:
        with banco.escrever() as s:
            t = self._tarefa(s, id_)
            if t is None:
                return
            t.estado, t.erro, t.terminado_em = "erro", mensagem[:1000], agora()
            if t.tipo == "texto" and t.documento:
                t.documento.situacao_texto, t.documento.erro_texto = "erro", mensagem[:1000]
                # sem texto não há o que extrair: melhor dizer do que esperar para sempre
                s.execute(
                    update(Tarefa)
                    .where(Tarefa.documento_id == t.documento_id, Tarefa.tipo == "extracao",
                           Tarefa.estado == "pendente")
                    .values(estado="erro", terminado_em=agora(),
                            erro="O texto deste documento não pôde ser lido.")
                )

    # ---------------------------------------------------------------- texto
    def _ler_texto(self, id_: int) -> None:
        with banco.escrever() as s:
            t = self._tarefa(s, id_)
            if t is None:
                return None
            doc_id, forcar = t.documento_id, t.forcar_ocr
            t.documento.situacao_texto = "lendo"
        arquivo = armazenamento.pdf(doc_id)
        if arquivo is None:
            return self._terminar_mal(id_, "O arquivo PDF não está mais na pasta de dados.")
        try:
            lido = texto.ler(arquivo, forcar_ocr=forcar, parar=self._parar.is_set)
        except InterruptedError:
            return None  # desligando: ao ligar de novo, volta para a fila
        except texto.PdfRuim as e:
            return self._terminar_mal(id_, str(e))
        with banco.escrever() as s:
            t = self._tarefa(s, id_)
            if t is None:
                return None  # excluído enquanto era lido
            armazenamento.gravar_texto(doc_id, lido.texto)
            d = t.documento
            d.situacao_texto, d.erro_texto = "pronto", ""
            d.paginas, d.origem_texto, d.caracteres = lido.paginas, lido.origem, len(lido.texto)
            t.estado, t.erro, t.terminado_em = "feita", "", agora()
        self.acordar()

    # ---------------------------------------------------------------- extração
    def _extrair(self, id_: int) -> None:
        with banco.escrever() as s:
            t = self._tarefa(s, id_)
            if t is None:
                return None
            lote, prefs = t.lote, preferencias.todas(s)
            doc_id, esquema = t.documento_id, lote.dicionario.esquema
            teto = prefs["teto_mensal_usd"]
            pago = catalogo.custo(lote.provedor, lote.modelo, 1, 1, precos=prefs["precos"]) != 0
            if teto and pago and gasto_do_mes(s) >= teto:
                t.estado = "pendente"
                interromper(
                    s, lote.id,
                    f"O gasto do mês chegou ao teto de US$ {teto:.2f}. "
                    "Aumente o teto em Configurações para continuar.",
                )
                return None
        try:
            r = extrair(
                esquema, armazenamento.ler_texto(doc_id), provedor=lote.provedor,
                modelo=lote.modelo, esforco=lote.esforco, precos=prefs["precos"],
                janelas=prefs["janelas"],
            )
        except ErroDoProvedor as e:
            return self._tratar_erro(id_, e)
        except ValueError as e:
            return self._terminar_mal(id_, str(e))
        with banco.escrever() as s:
            t = self._tarefa(s, id_)
            if t is None:
                return None
            nova = Extracao(
                documento_id=doc_id, dicionario_id=lote.dicionario_id, provedor=lote.provedor,
                modelo=lote.modelo, saida=r.saida, avisos=r.avisos[:200], leituras=r.leituras,
                tokens_entrada=r.tokens_entrada, tokens_saida=r.tokens_saida,
                custo_usd=r.custo_usd, caracteres_usados=r.caracteres_usados,
                caracteres_totais=r.caracteres_totais, segundos=r.segundos,
                total_variaveis=len(achatar(esquema, r.saida)),
            )
            anterior = ultima_extracao(s, doc_id)
            s.add(nova)
            s.flush()
            if anterior:
                aproveitar_revisao(s, anterior, nova, esquema)
            t.estado, t.erro, t.terminado_em = "feita", "", agora()
        return None

    def _tratar_erro(self, id_: int, e: ErroDoProvedor) -> None:
        with banco.escrever() as s:
            t = self._tarefa(s, id_)
            if t is None:
                return
            if t.lote.interrompido:  # cancelado enquanto a chamada estava no ar
                t.estado, t.erro, t.terminado_em = "cancelada", t.lote.interrompido, agora()
                return
            if e.tipo in TENTA_DE_NOVO and t.tentativas < TENTATIVAS:
                espera = e.espera or min(5 * 2**t.tentativas, 300)
                t.estado, t.erro = "pendente", e.mensagem
                t.tentar_apos = agora() + timedelta(seconds=espera)
                return
            t.estado, t.erro, t.terminado_em = "erro", e.mensagem, agora()
            if e.tipo in PARA_O_LOTE:
                interromper(s, t.lote_id, e.mensagem)


def ultima_extracao(s: Session, documento_id: str) -> Extracao | None:
    return s.scalar(
        select(Extracao).where(Extracao.documento_id == documento_id)
        .order_by(Extracao.id.desc()).limit(1)
    )


def aproveitar_revisao(s: Session, anterior: Extracao, nova: Extracao, esquema: dict) -> None:
    """Reextrair não joga fora o que já foi revisado: ver ``nucleo.revisao.derivar``."""
    antigas = {x["caminho"]: x for x in achatar(anterior.dicionario.esquema, anterior.saida)}
    conhecidas = {}
    for a in anterior.avaliacoes:
        if a.caminho not in antigas:
            continue
        if a.tem_correcao:
            conhecidas[a.caminho] = (a.resultado, a.valor_corrigido)
        elif a.resultado == "correto":
            conhecidas[a.caminho] = (a.resultado, antigas[a.caminho]["valor"])
    linhas = achatar(esquema, nova.saida)
    chaves = {x["caminho"]: x["chave"] for x in linhas}
    for caminho, (resultado, corrigido) in derivar(linhas, conhecidas).items():
        s.add(
            Avaliacao(
                extracao_id=nova.id, caminho=caminho, chave=chaves[caminho], resultado=resultado,
                tem_correcao=resultado == "incorreto", valor_corrigido=corrigido, derivada=True,
            )
        )


fila = Fila()
