"""Acesso ao SQLite.

Decisões, com o motivo de cada uma em ``docs/desenvolvimento/decisoes.md``:

- journal clássico, e não WAL: o WAL depende de memória compartilhada, que o
  compartilhamento de pastas do Docker Desktop (Mac e Windows) não garante;
- uma escrita por vez, com trava do processo e ``BEGIN IMMEDIATE``: ninguém
  descobre no meio da transação que o banco estava ocupado;
- ``portao``: restaurar uma cópia troca o arquivo do banco, e isso só acontece
  com nenhuma sessão aberta.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from verum.config import config

NOME = "verum.db"


def caminho() -> Path:
    return config().dados / NOME


def url(arquivo: Path | None = None) -> str:
    return f"sqlite:///{(arquivo or caminho()).resolve()}"


def criar_engine(arquivo: Path | None = None) -> Engine:
    # NullPool: abrir um SQLite custa microssegundos, e conexão guardada seguraria o
    # arquivo antigo aberto depois de uma restauração
    engine = create_engine(url(arquivo), poolclass=NullPool, connect_args={"timeout": 30})

    @event.listens_for(engine, "connect")
    def _ao_conectar(conexao, _):
        conexao.isolation_level = None  # quem abre transação somos nós, abaixo
        for pragma in (
            "journal_mode=TRUNCATE", "synchronous=FULL", "foreign_keys=ON", "busy_timeout=30000",
        ):
            conexao.execute(f"PRAGMA {pragma}")

    @event.listens_for(engine, "begin")
    def _ao_comecar(conexao):
        imediata = conexao.get_execution_options().get("escrita")
        conexao.exec_driver_sql("BEGIN IMMEDIATE" if imediata else "BEGIN")

    return engine


class Portao:
    """Muitas sessões ao mesmo tempo, ou uma troca de arquivo sozinha."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._abertas = 0
        self._fechado = False

    @contextmanager
    def passar(self) -> Iterator[None]:
        with self._cond:
            self._cond.wait_for(lambda: not self._fechado)
            self._abertas += 1
        try:
            yield
        finally:
            with self._cond:
                self._abertas -= 1
                self._cond.notify_all()

    @contextmanager
    def fechar(self, espera: float = 60) -> Iterator[None]:
        with self._cond:
            if self._fechado:
                raise RuntimeError("Já há uma restauração em andamento.")
            self._fechado = True
            if not self._cond.wait_for(lambda: self._abertas == 0, timeout=espera):
                self._fechado = False
                self._cond.notify_all()
                raise TimeoutError("O banco está em uso. Tente de novo em instantes.")
        try:
            yield
        finally:
            with self._cond:
                self._fechado = False
                self._cond.notify_all()


portao = Portao()
_escrita = threading.Lock()
_engine: Engine | None = None
epoca = 0
"""Muda quando o arquivo do banco é trocado. Quem começou um trabalho antes da troca
confere isto antes de gravar: a tarefa 12 do banco antigo não é a 12 do novo."""


def engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = criar_engine()
    return _engine


def esquecer_engine() -> None:
    global _engine, epoca
    epoca += 1
    if _engine is not None:
        _engine.dispose()
    _engine = None


@contextmanager
def ler() -> Iterator[Session]:
    with portao.passar(), Session(engine(), expire_on_commit=False) as s:
        yield s


@contextmanager
def escrever() -> Iterator[Session]:
    """Transação de escrita. Curta: nunca chame um modelo de IA aqui dentro."""
    with portao.passar(), _escrita:
        conexao = engine().connect().execution_options(escrita=True)
        try:
            with Session(conexao, expire_on_commit=False) as s:
                yield s
                s.commit()
        finally:
            conexao.close()


class BancoInacessivel(RuntimeError):
    """Não deu para abrir o banco, o que não diz nada sobre ele estar bom ou ruim."""


def corrompido(e: sqlite3.Error) -> bool:
    """Arquivo estragado mesmo, e não disco cheio ou arquivo em uso, que passam."""
    codigo = (getattr(e, "sqlite_errorcode", None) or 0) & 0xFF
    return codigo in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB)


def integro(arquivo: Path) -> str:
    """Vazio se o arquivo é um banco são; senão, o problema.

    Abre para escrita de propósito: se a luz caiu no meio de uma gravação, é nesta
    abertura que o SQLite desfaz o que ficou pela metade. Só para leitura, ele não
    consegue, e um banco bom passaria por corrompido.
    """
    try:
        con = sqlite3.connect(f"file:{arquivo.resolve()}?mode=rw", uri=True, timeout=30)
        try:
            resposta = con.execute("PRAGMA quick_check(3)").fetchall()
        finally:
            con.close()
    except sqlite3.DatabaseError as e:
        if corrompido(e):
            return str(e)
        raise BancoInacessivel(
            f"Não consegui abrir {arquivo.name} ({e}). Outro programa pode estar usando o arquivo, ou "
            "falta permissão. Nada foi alterado."
        ) from e
    return "" if resposta == [("ok",)] else "; ".join(str(r[0]) for r in resposta)


def versao_do_arquivo(arquivo: Path) -> str | None:
    con = sqlite3.connect(f"file:{arquivo.resolve()}?mode=ro", uri=True, timeout=30)
    try:
        linha = con.execute("SELECT version_num FROM alembic_version").fetchone()
        return linha[0] if linha else None
    except sqlite3.OperationalError:
        return None
    finally:
        con.close()


def copiar(origem: Path, destino: Path) -> None:
    """Cópia consistente mesmo com o banco em uso (API de backup do próprio SQLite)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".parcial")
    parcial.unlink(missing_ok=True)
    de = sqlite3.connect(f"file:{origem.resolve()}?mode=ro", uri=True, timeout=30)
    para = sqlite3.connect(parcial)
    try:
        de.backup(para)
    except BaseException:
        para.close()
        parcial.unlink(missing_ok=True)  # num disco cheio, o resto da cópia só piora
        raise
    finally:
        para.close()
        de.close()
    parcial.replace(destino)


# --------------------------------------------------------------------------- #
# Migrações
# --------------------------------------------------------------------------- #
def _alembic():
    from alembic.config import Config

    c = Config()
    c.set_main_option("script_location", str(Path(__file__).parent / "migracoes"))
    return c


def versao_atual_do_codigo() -> str:
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(_alembic()).get_current_head()


def versoes_conhecidas() -> set[str]:
    from alembic.script import ScriptDirectory

    return {r.revision for r in ScriptDirectory.from_config(_alembic()).walk_revisions()}


def migrar(arquivo: Path | None = None) -> None:
    from alembic import command

    c = _alembic()
    c.attributes["arquivo"] = arquivo or caminho()
    command.upgrade(c, "head")
