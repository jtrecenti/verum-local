"""Ambiente do Alembic. O arquivo do banco vem de ``verum.banco.migrar``."""

from alembic import context
from sqlalchemy import event

from verum import banco
from verum.modelos import Base

arquivo = context.config.attributes.get("arquivo")
engine = banco.criar_engine(arquivo)


@event.listens_for(engine, "connect")
def _sem_chaves_estrangeiras(conexao, _):
    # recriar uma tabela (é assim que o SQLite altera coluna) apagaria em cascata as filhas
    conexao.execute("PRAGMA foreign_keys=OFF")


with engine.connect().execution_options(escrita=True) as conexao:
    context.configure(
        connection=conexao,
        target_metadata=Base.metadata,
        render_as_batch=True,
        transaction_per_migration=False,
    )
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
