"""Record where a commission was arranged, private by default."""

import sqlalchemy as sa
from alembic import op

revision = "e83237bf924a"
down_revision = "d8b1a7c3f502"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("commission_metadata", sa.Column("source", sa.String()))
    op.add_column("commission_metadata", sa.Column("source_public_override", sa.Boolean()))
    op.add_column(
        "app_settings",
        sa.Column("source_public", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("app_settings", "source_public")
    op.drop_column("commission_metadata", "source_public_override")
    op.drop_column("commission_metadata", "source")
