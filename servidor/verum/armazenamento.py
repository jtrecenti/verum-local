"""Os arquivos da pasta de dados.

Tudo que a pessoa produz mora numa pasta só, visível no computador dela::

    verum-dados/
      LEIA-ME.txt
      verum.db              o banco (dicionários, extrações, revisões)
      documentos/<id>/      o PDF original e o texto lido dele
      entrada/              PDFs largados aqui podem ser importados de uma vez
      copias/               cópias automáticas do banco
      lixeira/              documentos excluídos, por 30 dias

Regra de ouro: arquivo só aparece com o nome final quando está inteiro no disco
(temporário + fsync + rename). Faltar luz no meio nunca deixa um PDF pela metade
que pareça bom.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import time
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import BinaryIO

from verum.config import config

log = logging.getLogger(__name__)

DIAS_NA_LIXEIRA = 30
TAMANHO_MAXIMO = 500 * 1024 * 1024
FOLGA_DE_DISCO = 500 * 1024 * 1024
_ID = re.compile(r"^[0-9a-f]{12}$")

LEIA_ME = """VERUM LOCAL - PASTA DE DADOS

Esta pasta guarda tudo: documentos, dicionários, extrações e revisões.
Ela é sua e fica no seu computador. Apagar ou recriar o contêiner não mexe nela.

  verum.db      o banco de dados
  documentos/   os PDFs originais e o texto lido de cada um
  entrada/      largue PDFs aqui e use "Importar da pasta" na tela Documentos
  copias/       cópias automáticas do banco (uma por dia e antes de atualizar)
  lixeira/      documentos excluídos, guardados por 30 dias

Para fazer uma cópia de segurança completa: Configurações > Armazenamento > Baixar cópia.
Com o Verum parado, copiar esta pasta inteira também funciona.
Não abra a mesma pasta em dois computadores ao mesmo tempo (Dropbox, OneDrive e
Google Drive sincronizando o verum.db em uso podem estragá-lo).

As chaves de API NÃO ficam aqui.
"""


class ArquivoRecusado(ValueError):
    pass


def raiz() -> Path:
    return config().dados


def pasta(nome: str) -> Path:
    return raiz() / nome


def preparar() -> None:
    for nome in ("documentos", "entrada", "copias", "lixeira"):
        pasta(nome).mkdir(parents=True, exist_ok=True)
    leia_me = raiz() / "LEIA-ME.txt"
    if not leia_me.exists():
        gravar(leia_me, LEIA_ME.encode())
    # sobra de envio interrompido: nunca chegou a ter nome final
    for resto in pasta("documentos").glob(".chegando-*"):
        if resto.is_dir():
            shutil.rmtree(resto, ignore_errors=True)
        else:
            resto.unlink(missing_ok=True)
    esvaziar_lixeira()


def sincronizar_pasta(p: Path) -> None:
    try:
        fd = os.open(p, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass  # nem todo compartilhamento de pasta aceita fsync em diretório


def gravar(destino: Path, conteudo: bytes, modo: int = 0o644) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(f".{destino.name}.parcial")
    fd = os.open(parcial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, modo)
    with os.fdopen(fd, "wb") as f:
        f.write(conteudo)
        f.flush()
        os.fsync(f.fileno())
    parcial.replace(destino)
    sincronizar_pasta(destino.parent)


def nome_seguro(nome: str) -> str:
    """O nome original, sem o que Windows, Mac ou Linux recusariam."""
    nome = unicodedata.normalize("NFC", nome).replace("\\", "/").rsplit("/", 1)[-1]
    nome = re.sub(r'[\x00-\x1f\x7f<>:"|?*]', "_", nome).strip(" .")
    # sempre .pdf no fim: em "0001234-56.2020.8.26.0100" o que vem depois do ponto não é extensão
    final = nome[-4:] if nome.lower().endswith(".pdf") else ".pdf"
    tronco = nome.removesuffix(final).strip(" .") or "documento"
    tronco = tronco.encode(errors="ignore")[:196].decode(errors="ignore").strip(" .")
    return f"{tronco}{final}"


def exigir_espaco(necessario: int) -> None:
    livre = shutil.disk_usage(raiz()).free
    if livre < necessario + FOLGA_DE_DISCO:
        raise ArquivoRecusado(
            f"O disco está quase cheio ({livre / 1e9:.1f} GB livres). "
            "Libere espaço antes de continuar."
        )


def receber(entrada: BinaryIO) -> tuple[Path, str, int]:
    """Guarda o que chega num temporário. Devolve ``(temporário, sha256, tamanho)``."""
    exigir_espaco(0)
    parcial = pasta("documentos") / f".chegando-{os.urandom(6).hex()}"
    resumo, tamanho = hashlib.sha256(), 0
    try:
        with parcial.open("wb") as f:
            while bloco := entrada.read(1 << 20):
                if not tamanho and b"%PDF-" not in bloco[:1024]:
                    raise ArquivoRecusado("O arquivo não é um PDF.")
                tamanho += len(bloco)
                if tamanho > TAMANHO_MAXIMO:
                    raise ArquivoRecusado(
                        f"O arquivo passa de {TAMANHO_MAXIMO // 1024**2} MB."
                    )
                resumo.update(bloco)
                f.write(bloco)
            if not tamanho:
                raise ArquivoRecusado("O arquivo está vazio.")
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    return parcial, resumo.hexdigest(), tamanho


def pasta_do_documento(id_: str) -> Path:
    if not _ID.match(id_):
        raise ValueError("id de documento inválido")
    return pasta("documentos") / id_


def instalar(parcial: Path, id_: str, nome: str) -> Path:
    destino = pasta_do_documento(id_)
    destino.mkdir(parents=True, exist_ok=True)
    final = destino / nome_seguro(nome)
    parcial.replace(final)
    sincronizar_pasta(destino)
    return final


def pdf(id_: str) -> Path | None:
    achados = sorted(p for p in pasta_do_documento(id_).glob("*") if p.suffix.lower() == ".pdf")
    return achados[0] if achados else None


def gravar_texto(id_: str, texto: str) -> None:
    gravar(pasta_do_documento(id_) / "texto.txt", texto.encode())


def ler_texto(id_: str) -> str:
    arquivo = pasta_do_documento(id_) / "texto.txt"
    return arquivo.read_text(encoding="utf-8") if arquivo.exists() else ""


def jogar_fora(id_: str, descricao: dict) -> None:
    origem = pasta_do_documento(id_)
    if origem.exists():
        gravar(origem / "documento.json", json.dumps(descricao, ensure_ascii=False).encode())
        destino = pasta("lixeira") / id_
        shutil.rmtree(destino, ignore_errors=True)
        os.utime(origem)
        origem.replace(destino)


def esvaziar_lixeira(dias: int = DIAS_NA_LIXEIRA) -> None:
    limite = time.time() - dias * 86400
    for p in pasta("lixeira").iterdir():
        if p.is_dir() and p.stat().st_mtime < limite:
            shutil.rmtree(p, ignore_errors=True)


def recuperar_da_lixeira(ids: Iterable[str]) -> list[str]:
    """Traz de volta os arquivos de documentos que o banco conhece e sumiram da pasta.

    Acontece ao voltar a uma cópia do banco feita antes de uma exclusão, ou antes de uma
    restauração completa, que guarda a pasta inteira em ``copias/antes-de-restaurar-…``.
    """
    voltaram = []
    guardados = sorted(pasta("copias").glob("antes-de-restaurar-*/documentos"), reverse=True)
    for id_ in ids:
        origem, destino = pasta("lixeira") / id_, pasta_do_documento(id_)
        if not destino.exists() and origem.exists():
            origem.replace(destino)
            voltaram.append(id_)
        elif not destino.exists() and (g := next((g / id_ for g in guardados if (g / id_).exists()), None)):
            # copiado, e não movido: aquela pasta também é uma cópia de segurança, e fica inteira
            chegando = pasta("documentos") / f".chegando-{os.urandom(6).hex()}"
            try:
                exigir_espaco(tamanho_da_pasta(g))
                shutil.copytree(g, chegando)
            except (ArquivoRecusado, OSError) as e:
                # o diagnóstico aponta os que ficaram sem PDF; ligar é mais importante
                log.error("não consegui trazer de volta o PDF de %s: %s", id_, e)
                shutil.rmtree(chegando, ignore_errors=True)
                continue
            for p in chegando.iterdir():
                sincronizar_pasta(p)
            chegando.replace(destino)
            voltaram.append(id_)
    return voltaram


def nome_da_entrada(p: Path) -> str:
    """``proc1/sentenca.pdf`` vira ``proc1 - sentenca.pdf``: sem a pasta, seriam iguais."""
    return " - ".join(p.relative_to(pasta("entrada")).parts)


def pdfs_na_entrada() -> list[Path]:
    base = pasta("entrada")
    return sorted(
        p for p in base.rglob("*")
        if p.is_file() and not p.is_symlink() and p.suffix.lower() == ".pdf"
        and not p.name.startswith(".")
    )


def tamanho_da_pasta(p: Path) -> int:
    total = 0
    for base, _, nomes in os.walk(p):
        for n in nomes:
            try:
                total += os.lstat(os.path.join(base, n)).st_size
            except OSError:
                pass
    return total


# --------------------------------------------------------------------------- #
# Onde a pasta está de verdade
# --------------------------------------------------------------------------- #
_REDE = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "fuse.sshfs", "fuse.rclone", "9p-rede"}


def montagem() -> tuple[str, str] | None:
    """``(ponto de montagem, sistema de arquivos)`` de onde a pasta está. Só no Linux."""
    try:
        linhas = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return None
    alvo = raiz().resolve()
    melhor: tuple[str, str] | None = None
    for linha in linhas:
        antes, _, depois = linha.partition(" - ")
        ponto = antes.split()[4].replace("\\040", " ")
        if (alvo == Path(ponto) or Path(ponto) in alvo.parents) and (
            melhor is None or len(ponto) >= len(melhor[0])
        ):
            melhor = (ponto, depois.split()[0])
    return melhor


def sumiria_com_o_conteiner() -> bool:
    """A pasta de dados está DENTRO do contêiner, sem volume montado?

    É a forma mais comum de perder tudo com Docker: funciona perfeitamente até o dia
    em que o contêiner é recriado.
    """
    m = montagem()
    return config().no_docker and m is not None and m[0] == "/"


def em_rede() -> bool:
    m = montagem()
    return m is not None and m[1] in _REDE
