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
import zipfile
from collections.abc import Iterator
from datetime import datetime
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


def _marca() -> str:
    return datetime.now().strftime("%Y-%m-%d-%H%M%S")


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


def fazer(motivo: str = "diaria") -> Path:
    destino = armazenamento.pasta("copias") / f"verum-{_marca()}-{motivo}.db"
    banco.copiar(banco.caminho(), destino)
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
    """Ao ligar: se o banco estiver corrompido, volta a última cópia boa.

    O arquivo ruim nunca é apagado, só sai do caminho. Devolve o aviso para a tela.
    """
    atual = banco.caminho()
    if not atual.exists():
        return None
    problema = banco.integro(atual)
    if not problema:
        return None
    log.error("banco corrompido: %s", problema)
    ruim = atual.with_name(f"verum-corrompido-{_marca()}.db")
    atual.replace(ruim)
    diario = atual.with_name(f"{atual.name}-journal")
    if diario.exists():
        diario.replace(ruim.with_name(f"{ruim.name}-journal"))
    for c in listar():
        copia = caminho_da_copia(c["nome"])
        if not banco.integro(copia):
            banco.copiar(copia, atual)
            return (
                f"O banco de dados estava corrompido e foi trocado pela cópia de "
                f"{datetime.fromisoformat(c['criada_em']):%d/%m/%Y às %H:%M}. O que foi feito "
                f"depois disso não está aqui. O arquivo com defeito foi guardado como {ruim.name}."
            )
    return (
        f"O banco de dados estava corrompido e não havia cópia boa para voltar. O Verum começou "
        f"um banco novo. O arquivo com defeito foi guardado como {ruim.name}, e os PDFs continuam "
        "na pasta documentos."
    )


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
        guarda = armazenamento.pasta("copias") / f"antes-de-restaurar-{_marca()}"
        with banco.portao.fechar():
            banco.esquecer_engine()
            guarda.mkdir()
            trocas = [
                (banco.caminho(), guarda / banco.NOME, novo),
                (armazenamento.pasta("documentos"), guarda / "documentos", trabalho / "documentos"),
            ]
            feitas: list[tuple[Path, Path]] = []
            try:
                for atual, velho, nova in trocas:
                    atual.replace(velho)
                    feitas.append((velho, atual))
                    nova.replace(atual)
            except OSError:
                for velho, atual in reversed(feitas):  # volta ao que era
                    if atual.is_dir():
                        shutil.rmtree(atual, ignore_errors=True)
                    velho.replace(atual)
                raise
        return {"documentos": manifesto.get("documentos", 0), "guardado_em": f"copias/{guarda.name}"}
    finally:
        shutil.rmtree(trabalho, ignore_errors=True)


def restaurar_banco(nome: str) -> dict:
    """Volta o banco para uma cópia automática. Os PDFs ficam onde estão."""
    origem = caminho_da_copia(nome)
    _conferir_banco(origem)
    novo = banco.caminho().with_suffix(".voltando")
    banco.copiar(origem, novo)
    try:
        banco.migrar(novo)
        with banco.portao.fechar():
            fazer("restauracao")
            banco.esquecer_engine()
            novo.replace(banco.caminho())
    finally:
        novo.unlink(missing_ok=True)
    con = sqlite3.connect(banco.caminho())
    ids = [r[0] for r in con.execute("SELECT id FROM documentos")]
    con.close()
    return {"documentos": len(ids), "recuperados": armazenamento.recuperar_da_lixeira(ids)}


def limpar_restos() -> None:
    for resto in armazenamento.pasta("copias").glob(".*-*"):
        shutil.rmtree(resto, ignore_errors=True)
