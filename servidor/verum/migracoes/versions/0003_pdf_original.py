"""Como o documento foi ao modelo: texto ou o PDF original"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lotes", sa.Column("envio", sa.String(length=14), nullable=False, server_default="texto"))
    op.add_column("extracoes", sa.Column("enviado", sa.String(length=10), nullable=False, server_default="texto"))


def downgrade() -> None:
    op.drop_column("extracoes", "enviado")
    op.drop_column("lotes", "envio")
