"""album photos by month

Revision ID: 0002
Revises: 0001
Create Date: 2027-01-01
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "album_photos",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("month", sa.SmallInteger, nullable=False),
        sa.Column("file", sa.String(64), nullable=False),
        sa.Column("author_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("child_id", "month", name="uq_album_month"),
    )


def downgrade() -> None:
    op.drop_table("album_photos")
