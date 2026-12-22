"""Livro de gastos, separado das extrações"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gastos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False),
        sa.Column("provedor", sa.String(length=20), nullable=False),
        sa.Column("modelo", sa.String(length=120), nullable=False),
        sa.Column("uso", sa.String(length=20), nullable=False),
        sa.Column("tokens_entrada", sa.Integer(), nullable=False),
        sa.Column("tokens_saida", sa.Integer(), nullable=False),
        sa.Column("custo_usd", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gastos")),
    )
    op.create_index(op.f("ix_gastos_criado_em"), "gastos", ["criado_em"])
    op.execute(
        "INSERT INTO gastos (criado_em, provedor, modelo, uso, tokens_entrada, tokens_saida, custo_usd) "
        "SELECT criado_em, provedor, modelo, 'extracao', tokens_entrada, tokens_saida, custo_usd "
        "FROM extracoes WHERE provedor <> 'demo'"
    )


def downgrade() -> None:
    op.drop_table("gastos")
