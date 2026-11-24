"""versiones borradas: los tombstones recuerdan su versión (módulo 89)

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-13 20:20:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "versiones_borradas",
        sa.Column("entidad", sa.String(length=20), nullable=False),
        sa.Column("clave", sa.String(length=40), nullable=False),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("entidad", "clave"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("versiones_borradas")
