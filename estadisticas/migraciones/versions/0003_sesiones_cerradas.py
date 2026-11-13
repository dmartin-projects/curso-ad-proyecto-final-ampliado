"""sesiones cerradas (módulo 92)

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-13 18:30:00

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
        "sesiones_cerradas",
        sa.Column("sid", sa.String(length=36), nullable=False),
        sa.Column("hasta", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("sid"),
    )
    op.create_index(op.f("ix_sesiones_cerradas_hasta"), "sesiones_cerradas", ["hasta"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_sesiones_cerradas_hasta"), table_name="sesiones_cerradas")
    op.drop_table("sesiones_cerradas")
