"""Store anonymous likes scoped to a single commission."""

import sqlalchemy as sa
from alembic import op

revision = "d8b1a7c3f502"
down_revision = "c61ea3b849d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "commission_likes",
        sa.Column("commission_id", sa.Integer(), sa.ForeignKey("commissions.id", ondelete="CASCADE")),
        sa.Column("token", sa.Uuid()),
        sa.PrimaryKeyConstraint("commission_id", "token"),
    )


def downgrade() -> None:
    op.drop_table("commission_likes")
