"""Normalize commission sources without changing field visibility."""

import sqlalchemy as sa
from alembic import op

revision = "ab7c1d32948f"
down_revision = "f8a9ce176b32"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
    )
    op.create_index("uq_sources_name_lower", "sources", [sa.text("lower(name)")], unique=True)
    op.create_table(
        "source_aliases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("sources.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("alias", sa.String(), nullable=False),
        sa.Column("alias_lower", sa.String(), nullable=False, unique=True),
    )
    op.create_table(
        "commission_sources",
        sa.Column("commission_id", sa.Integer(), sa.ForeignKey("commissions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("sources.id", ondelete="CASCADE"),
                  primary_key=True),
    )
    # Preserve the first spelling used for each channel, including names with commas.
    op.execute("""
        INSERT INTO sources (name)
        SELECT DISTINCT ON (lower(trim(source))) trim(source)
        FROM commission_metadata WHERE trim(source) <> ''
        ORDER BY lower(trim(source)), commission_id
    """)
    op.execute("""
        INSERT INTO commission_sources (commission_id, source_id)
        SELECT m.commission_id, s.id FROM commission_metadata m
        JOIN sources s ON lower(trim(m.source)) = lower(s.name)
    """)
    op.drop_column("commission_metadata", "source")


def downgrade() -> None:
    op.add_column("commission_metadata", sa.Column("source", sa.String()))
    op.execute("""
        UPDATE commission_metadata m SET source = (
            SELECT string_agg(s.name, ', ' ORDER BY s.name)
            FROM commission_sources cs JOIN sources s ON cs.source_id = s.id
            WHERE cs.commission_id = m.commission_id
        )
    """)
    op.drop_table("commission_sources")
    op.drop_table("source_aliases")
    op.drop_table("sources")
