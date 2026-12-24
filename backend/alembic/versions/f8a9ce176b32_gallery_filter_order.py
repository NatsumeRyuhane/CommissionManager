"""Store the site's gallery filter group order."""

import sqlalchemy as sa
from alembic import op

revision = "f8a9ce176b32"
down_revision = "e83237bf924a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("app_settings", sa.Column("filter_order", sa.JSON()))


def downgrade() -> None:
    op.drop_column("app_settings", "filter_order")
