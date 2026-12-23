"""Track direct upload sessions created by API keys.

Existing sessions retain a NULL owner and remain admin-only.
"""

import sqlalchemy as sa
from alembic import op

revision = "c61ea3b849d2"
down_revision = "b3d9f1a4c7e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "upload_sessions",
        sa.Column("api_key_id", sa.Integer(), sa.ForeignKey("api_keys.id", ondelete="SET NULL")),
    )


def downgrade() -> None:
    op.drop_column("upload_sessions", "api_key_id")
