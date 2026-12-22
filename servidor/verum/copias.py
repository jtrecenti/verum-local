"""Cópias de segurança: as automáticas do banco e a completa, em .zip.

A automática guarda só o banco, porque é o que muda: PDF, uma vez guardado, nunca
é alterado, e o excluído fica 30 dias na lixeira. A completa leva tudo, menos as
chaves de API.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import time
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import BinaryIO

from verum import __version__, armazenamento, banco
from verum.config import config

log = logging.getLogger(__name__)

FORMATO = 1
_NOME = re.compile(r"^verum-(\d{4}-\d{2}-\d{2}-\d{6})-(\w+)\.db$")
_ARQUIVO_DE_DOCUMENTO = re.compile(r"^documentos/[0-9a-f]{12}/[^/]+$")


class CopiaInvalida(ValueError):
    pass


class BancoComDefeito(RuntimeError):
    pass


_uma_por_vez = threading.Lock()
problema = ""
"""Defeito que a cópia automática achou no banco em uso. A tela mostra."""


def _marca() -> str:
    return datetime.now().strftime("%Y-%m-%d-%H%M%S")


def _nome_livre(modelo: str) -> Path:
    """O nome leva o segundo. Duas cópias no mesmo segundo se apagariam: a outra espera."""
    while (p := armazenamento.pasta("copias") / modelo.format(_marca())).exists():
        time.sleep(0.1)
    return p


# --------------------------------------------------------------------------- #
# Automáticas
# --------------------------------------------------------------------------- #
def listar() -> list[dict]:
    saida = []
    for p in armazenamento.pasta("copias").glob("verum-*.db"):
        if m := _NOME.match(p.name):
            quando = datetime.strptime(m[1], "%Y-%m-%d-%H%M%S")
            saida.append(
                {"nome": p.name, "motivo": m[2], "tamanho": p.stat().st_size,
                 "criada_em": quando.astimezone().isoformat()}
            )
    return sorted(saida, key=lambda c: c["nome"], reverse=True)


def fazer(motivo: str = "diaria", *, conferir: bool = True) -> Path:
    # a cópia do dia e a pedida pela pessoa podem coincidir; uma de cada vez
    with _uma_por_vez:
        return _fazer(motivo, conferir)


def _fazer(motivo: str, conferir: bool) -> Path:
    global problema
    destino = _nome_livre(f"verum-{{}}-{motivo}.db")
    nova = destino.with_name(".conferindo.db")
    try:
        banco.copiar(banco.caminho(), nova)
        defeito = banco.integro(nova) if conferir else ""
    except sqlite3.DatabaseError as e:
        if not banco.corrompido(e):  # disco cheio, por exemplo: o banco está bom
            raise
        defeito = str(e)
    if defeito:
        # sair antes de reciclar: cópias de um banco ruim empurrariam as boas para fora
        nova.unlink(missing_ok=True)
        problema = (
            f"O banco de dados está com defeito ({defeito[:100]}). As cópias boas foram mantidas. "
            "Reinicie o Verum: ao ligar, ele volta à última cópia boa."
        )
        raise BancoComDefeito(problema)
    problema = ""
    nova.replace(destino)
    # só as diárias são recicladas: a de antes de uma atualização ou restauração é a
    # que se procura semanas depois
    diarias = [c["nome"] for c in listar() if c["motivo"] == "diaria"]
    for velha in diarias[config().copias_automaticas:]:
        (destino.parent / velha).unlink(missing_ok=True)
    return destino


def fazer_se_preciso() -> Path | None:
    """Uma por dia, e só se algo mudou desde a última."""
    if not banco.caminho().exists():
        return None
    ultima = next(iter(listar()), None)
    if ultima:
        quando = datetime.fromisoformat(ultima["criada_em"])
        idade = datetime.now().astimezone() - quando
        if idade.total_seconds() < 86400 or banco.caminho().stat().st_mtime < quando.timestamp():
            return None
    return fazer()


def caminho_da_copia(nome: str) -> Path:
    if not _NOME.match(nome):
        raise CopiaInvalida("Cópia não encontrada.")
    p = armazenamento.pasta("copias") / nome
    if not p.exists():
        raise CopiaInvalida("Cópia não encontrada.")
    return p


def socorrer_banco() -> str | None:
    """Ao ligar: se o banco estiver corrompido ou sumido, volta a última cópia boa.

    O arquivo ruim nunca é apagado, só sai do caminho. Devolve o aviso para a tela.
    """
    atual = banco.caminho()
    if not atual.exists() or not atual.stat().st_size:
        # sem banco e sem nada feito, é a primeira vez; com cópias, algo se perdeu
        if not listar() and not any(armazenamento.pasta("documentos").iterdir()):
            return None
        o_que, guardado = "não estava na pasta de dados", ""
    elif defeito := banco.integro(atual):
        log.error("banco corrompido: %s", defeito)
        ruim = atual.with_name(f"verum-corrompido-{_marca()}.db")
        o_que, guardado = "estava corrompido", f" O arquivo com defeito foi guardado como {ruim.name}."
    else:
        return None

    boa = next((c for c in listar() if _serve(c["nome"])), None)
    novo = atual.with_suffix(".voltando")
    if boa:  # primeiro a cópia, inteira; se o disco encher aqui, nada saiu do lugar
        banco.copiar(caminho_da_copia(boa["nome"]), novo)
    diario = atual.with_name(f"{atual.name}-journal")
    if guardado:
        atual.replace(ruim)
        if diario.exists():
            diario.replace(ruim.with_name(f"{ruim.name}-journal"))
    # um diário do banco antigo seria aplicado por cima do novo
    diario.unlink(missing_ok=True)
    if boa:
        novo.replace(atual)
        armazenamento.sincronizar_pasta(armazenamento.raiz())
        return (
            f"O banco de dados {o_que} e foi trocado pela cópia de "
            f"{datetime.fromisoformat(boa['criada_em']):%d/%m/%Y às %H:%M}. O que foi feito "
            f"depois disso não está aqui.{guardado}"
        )
    return (
        f"O banco de dados {o_que} e não havia cópia boa para voltar. O Verum começou um banco "
        f"novo.{guardado} Os PDFs continuam na pasta documentos."
    )


def _serve(nome: str) -> bool:
    try:
        return not banco.integro(caminho_da_copia(nome))
    except banco.BancoInacessivel:
        return False


# --------------------------------------------------------------------------- #
# Completa
# --------------------------------------------------------------------------- #
class _Cano:
    """Arquivo de escrita que guarda só o que ainda não foi enviado.

    Deixa o zip sair em pedaços direto para o navegador: com gigabytes de PDF, montar
    o arquivo antes exigiria o dobro do espaço em disco.
    """

    def __init__(self) -> None:
        self._partes: list[bytes] = []
        self._pos = 0

    def write(self, b: bytes) -> int:
        self._partes.append(bytes(b))
        self._pos += len(b)
        return len(b)

    def tell(self) -> int:
        return self._pos

    def flush(self) -> None: ...

    def tirar(self) -> bytes:
        dados, self._partes = b"".join(self._partes), []
        return dados


def completa() -> Iterator[bytes]:
    cano, indice = _Cano(), {}
    with tempfile.TemporaryDirectory(dir=armazenamento.pasta("copias"), prefix=".saindo-") as tmp:
        retrato = Path(tmp) / banco.NOME
        banco.copiar(banco.caminho(), retrato)
        con = sqlite3.connect(retrato)
        ids = [r[0] for r in con.execute("SELECT id FROM documentos ORDER BY id")]
        con.close()

        with zipfile.ZipFile(cano, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:

            def incluir(origem: Path, nome: str) -> Iterator[bytes]:
                resumo = hashlib.sha256()
                info = zipfile.ZipInfo.from_file(origem, nome, strict_timestamps=False)
                # PDF já é comprimido; tentar de novo só gasta tempo
                pdf = nome.lower().endswith(".pdf")
                info.compress_type = zipfile.ZIP_STORED if pdf else zipfile.ZIP_DEFLATED
                with origem.open("rb") as f, z.open(info, "w", force_zip64=True) as saida:
                    while bloco := f.read(1 << 20):
                        resumo.update(bloco)
                        saida.write(bloco)
                        yield cano.tirar()
                indice[nome] = resumo.hexdigest()

            yield from incluir(retrato, banco.NOME)
            for id_ in ids:
                for arquivo in sorted(armazenamento.pasta_do_documento(id_).glob("*")):
                    if arquivo.is_file() and not arquivo.name.startswith("."):
                        try:
                            yield from incluir(arquivo, f"documentos/{id_}/{arquivo.name}")
                        except FileNotFoundError:
                            log.warning("arquivo sumiu durante a cópia: %s", arquivo)
            z.writestr(
                "manifesto.json",
                json.dumps(
                    {"formato": FORMATO, "verum": __version__,
                     "banco": banco.versao_do_arquivo(retrato),
                     "criada_em": datetime.now().astimezone().isoformat(timespec="seconds"),
                     "documentos": len(ids), "sha256": indice},
                    ensure_ascii=False, indent=1,
                ),
            )
    yield cano.tirar()


def _conferir_e_abrir(arquivo: BinaryIO, destino: Path) -> dict:
    """Extrai a cópia para ``destino`` conferindo tudo antes de tocar nos dados atuais."""
    try:
        z = zipfile.ZipFile(arquivo)
        manifesto = json.loads(z.read("manifesto.json"))
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise CopiaInvalida("Este arquivo não é uma cópia de segurança do Verum Local.") from e
    if manifesto.get("formato") != FORMATO:
        raise CopiaInvalida("Esta cópia foi feita por uma versão mais nova do Verum. Atualize antes.")
    esperados: dict[str, str] = manifesto.get("sha256") or {}
    presentes = {i.filename: i for i in z.infolist() if i.filename != "manifesto.json"}
    if banco.NOME not in esperados or set(esperados) != set(presentes):
        raise CopiaInvalida("A cópia está incompleta.")
    armazenamento.exigir_espaco(sum(i.file_size for i in presentes.values()))
    for nome, resumo in esperados.items():
        partes = PurePosixPath(nome).parts
        # nome vindo de um zip de fora: só entra o que tem exatamente a forma esperada
        if nome != banco.NOME and (
            not _ARQUIVO_DE_DOCUMENTO.match(nome) or ".." in partes or "\\" in nome
        ):
            raise CopiaInvalida(f"A cópia tem um arquivo inesperado: {nome[:80]}")
        alvo = destino.joinpath(*partes)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        conta = hashlib.sha256()
        try:
            with z.open(presentes[nome]) as f, alvo.open("wb") as saida:
                while bloco := f.read(1 << 20):
                    conta.update(bloco)
                    saida.write(bloco)
                saida.flush()
                os.fsync(saida.fileno())
        except zipfile.BadZipFile as e:
            raise CopiaInvalida(f"A cópia está danificada: {nome[:80]}") from e
        if conta.hexdigest() != resumo:
            raise CopiaInvalida(f"A cópia está danificada: {nome[:80]}")
    return manifesto


def _conferir_banco(arquivo: Path) -> None:
    if problema := banco.integro(arquivo):
        raise CopiaInvalida(f"O banco desta cópia está danificado ({problema[:100]}).")
    if banco.versao_do_arquivo(arquivo) not in banco.versoes_conhecidas():
        raise CopiaInvalida("Esta cópia foi feita por uma versão mais nova do Verum. Atualize antes.")


def restaurar_completa(arquivo: BinaryIO) -> dict:
    """Troca tudo pelo conteúdo da cópia. O que havia vai para ``copias/antes-...``."""
    trabalho = Path(tempfile.mkdtemp(dir=armazenamento.pasta("copias"), prefix=".chegando-"))
    try:
        manifesto = _conferir_e_abrir(arquivo, trabalho)
        novo = trabalho / banco.NOME
        _conferir_banco(novo)
        banco.migrar(novo)
        (trabalho / "documentos").mkdir(exist_ok=True)
        guarda = _nome_livre("antes-de-restaurar-{}")
        with banco.portao.fechar(), _ou_segue_como_estava():
            _preparar_para_voltar(novo)
            guarda.mkdir()
            # São quatro trocas de nome, e a luz pode cair entre duas. O bilhete diz a
            # quem ligar depois que a troca não terminou; apagá-lo é o que a confirma.
            armazenamento.gravar(_bilhete(), json.dumps({"guarda": guarda.name}).encode())
            for atual, velho in _lugares(guarda):
                atual.replace(velho)
                (trabalho / atual.name).replace(atual)
            armazenamento.sincronizar_pasta(guarda)
            armazenamento.sincronizar_pasta(armazenamento.raiz())
            _bilhete().unlink()
            armazenamento.sincronizar_pasta(armazenamento.raiz())
        return {"documentos": manifesto.get("documentos", 0), "guardado_em": f"copias/{guarda.name}"}
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)


@contextmanager
def _ou_segue_como_estava() -> Iterator[None]:
    """Fecha o banco para a troca. Se ela falhar, os dados são os mesmos de antes, e a
    extração que estava no ar, já paga, ainda pode ser gravada."""
    epoca = banco.epoca
    banco.esquecer_engine()
    try:
        yield
    except Exception:
        desfazer_restauracao()
        banco.epoca = epoca
        raise


def _bilhete() -> Path:
    return armazenamento.raiz() / ".restaurando.json"


def _lugares(guarda: Path) -> list[tuple[Path, Path]]:
    """O que uma restauração troca: (onde fica, onde o antigo é guardado)."""
    return [
        (banco.caminho(), guarda / banco.NOME),
        (armazenamento.pasta("documentos"), guarda / "documentos"),
    ]


def desfazer_restauracao() -> str | None:
    """Uma restauração parou no meio: volta tudo ao que era. Pode ser repetida."""
    bilhete = _bilhete()
    if not bilhete.exists():
        return None
    guarda = armazenamento.pasta("copias") / Path(json.loads(bilhete.read_bytes())["guarda"]).name
    for atual, velho in _lugares(guarda):
        if not velho.exists():
            continue  # este ainda não tinha saído do lugar
        if atual.is_dir():
            shutil.rmtree(atual)
        velho.replace(atual)
    armazenamento.sincronizar_pasta(armazenamento.raiz())
    bilhete.unlink()
    if guarda.exists() and not any(guarda.iterdir()):
        guarda.rmdir()
    log.warning("uma restauração interrompida foi desfeita")
    return (
        "A restauração de uma cópia foi interrompida no meio. Seus dados voltaram a ser os de antes "
        "dela. Se ainda quiser a cópia, restaure de novo."
    )


def _preparar_para_voltar(novo: Path) -> None:
    """Acertos no banco que está para entrar no lugar do atual."""
    con = sqlite3.connect(novo)
    try:
        # extração que estava na fila quando a cópia foi feita não recomeça sozinha:
        # gastaria dinheiro sem ninguém ter clicado
        aviso = "Interrompida ao restaurar uma cópia. Extraia de novo para continuar."
        con.execute(
            "UPDATE lotes SET interrompido = ? WHERE id IN (SELECT lote_id FROM tarefas "
            "WHERE tipo = 'extracao' AND estado IN ('pendente', 'rodando'))", (aviso,))
        con.execute(
            "UPDATE tarefas SET estado = 'cancelada', erro = ?, terminado_em = ? "
            "WHERE tipo = 'extracao' AND estado IN ('pendente', 'rodando')",
            (aviso, datetime.now(UTC).replace(tzinfo=None).isoformat(" ")))
        con.commit()
        # o que já foi gasto continua gasto, ou voltar uma cópia zeraria o teto
        con.execute("ATTACH DATABASE ? AS atual", (str(banco.caminho().resolve()),))
        campos = "criado_em, provedor, modelo, uso, tokens_entrada, tokens_saida, custo_usd"
        try:
            con.execute(
                f"INSERT INTO main.gastos ({campos}) SELECT {campos} FROM atual.gastos "  # noqa: S608
                "WHERE criado_em NOT IN (SELECT criado_em FROM main.gastos)")
            con.commit()
        except sqlite3.DatabaseError as e:  # o atual pode ser justamente o estragado
            con.rollback()
            log.warning("não consegui levar os gastos do banco atual: %s", e)
    finally:
        con.close()


def restaurar_banco(nome: str) -> dict:
    """Volta o banco para uma cópia automática. Os PDFs ficam onde estão."""
    origem = caminho_da_copia(nome)
    _conferir_banco(origem)
    novo = banco.caminho().with_suffix(".voltando")
    banco.copiar(origem, novo)
    try:
        banco.migrar(novo)
        with banco.portao.fechar(), _ou_segue_como_estava():
            # sem conferir: quem volta a uma cópia pode estar fugindo de um banco ruim
            fazer("restauracao", conferir=False)
            _preparar_para_voltar(novo)
            novo.replace(banco.caminho())
    finally:
        novo.unlink(missing_ok=True)
    return trazer_da_lixeira()


def trazer_da_lixeira() -> dict:
    """Os PDFs de documentos que voltaram com a cópia. Também ao ligar: a luz pode ter caído
    entre a troca do banco e este passo, e a lixeira é esvaziada em 30 dias."""
    con = sqlite3.connect(banco.caminho())
    ids = [r[0] for r in con.execute("SELECT id FROM documentos")]
    con.close()
    return {"documentos": len(ids), "recuperados": armazenamento.recuperar_da_lixeira(ids)}


def limpar_restos() -> None:
    banco.caminho().with_suffix(".voltando").unlink(missing_ok=True)
    for resto in armazenamento.pasta("copias").glob(".*-*"):
        shutil.rmtree(resto, ignore_errors=True)
