"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-12-24
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _ts(name: str, nullable: bool = True, default_now: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=nullable,
        server_default=sa.func.now() if default_now else None,
    )


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger, primary_key=True),
        sa.Column("first_name", sa.String(128), nullable=False, server_default=""),
        sa.Column("username", sa.String(64)),
        sa.Column("active_child_id", sa.Integer),
        sa.Column("quiet_hours", sa.String(8), nullable=False, server_default="22-7"),
        sa.Column("notify_all_off", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("theme", sa.String(8), nullable=False, server_default="auto"),
        sa.Column("prefs", JSONB, nullable=False, server_default="{}"),
        sa.Column("referral_code", sa.String(16), nullable=False, unique=True),
        sa.Column("referred_by_id", sa.BigInteger),
        sa.Column("onboarding_done", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("expecting", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("pinned_message_id", sa.BigInteger),
        sa.Column("pinned_text", sa.Text),
        _ts("pinned_updated_at"),
        sa.Column("keyboard_mode", sa.String(8), nullable=False, server_default="day"),
        _ts("created_at", nullable=False, default_now=True),
    )

    op.create_table(
        "children",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("name", sa.String(64)),
        sa.Column("gender", sa.String(1)),
        sa.Column("birth_date", sa.Date),
        sa.Column("due_date", sa.Date),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Europe/Moscow"),
        sa.Column("city", sa.String(128)),
        sa.Column("goals", JSONB, nullable=False, server_default="[]"),
        sa.Column("bedtime_from", sa.Integer),
        sa.Column("bedtime_to", sa.Integer),
        sa.Column("wake_from", sa.Integer),
        sa.Column("wake_to", sa.Integer),
        sa.Column("regime", JSONB, nullable=False, server_default="{}"),
        sa.Column("photo_path", sa.String(256)),
        sa.Column("photo_file_id", sa.String(256)),
        sa.Column("created_by_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        _ts("created_at", nullable=False, default_now=True),
    )
    op.create_foreign_key(
        "fk_users_active_child", "users", "children", ["active_child_id"], ["id"], ondelete="SET NULL"
    )

    op.create_table(
        "memberships",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default="member"),
        sa.Column("notify", JSONB, nullable=False, server_default="{}"),
        _ts("joined_at", nullable=False, default_now=True),
        sa.UniqueConstraint("child_id", "user_id", name="uq_membership"),
    )
    op.create_index("ix_memberships_child_id", "memberships", ["child_id"])
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"])

    op.create_table(
        "invites",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("token", sa.String(32), nullable=False, unique=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        _ts("created_at", nullable=False, default_now=True),
        _ts("expires_at", nullable=False),
        sa.Column("used_count", sa.Integer, nullable=False, server_default="0"),
    )

    op.create_table(
        "sleep_sessions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False, server_default="day"),
        _ts("settle_start_at"),
        _ts("start_at"),
        _ts("end_at"),
        sa.Column("source", sa.String(16), nullable=False, server_default="bot"),
        sa.Column("created_by_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="SET NULL")),
        _ts("created_at", nullable=False, default_now=True),
    )
    op.create_index("ix_sleep_sessions_child_id", "sleep_sessions", ["child_id"])
    op.create_index("ix_sleep_child_start", "sleep_sessions", ["child_id", "start_at"])

    op.create_table(
        "night_wakings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("sleep_id", sa.Integer, sa.ForeignKey("sleep_sessions.id", ondelete="CASCADE"), nullable=False),
        _ts("start_at", nullable=False),
        _ts("end_at"),
        sa.Column("short", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_night_wakings_sleep_id", "night_wakings", ["sleep_id"])

    op.create_table(
        "care_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        _ts("start_at", nullable=False),
        _ts("end_at"),
        sa.Column("amount_ml", sa.Integer),
        sa.Column("note", sa.Text),
        sa.Column("data", JSONB, nullable=False, server_default="{}"),
        sa.Column("created_by_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="SET NULL")),
        _ts("created_at", nullable=False, default_now=True),
    )
    op.create_index("ix_care_events_child_id", "care_events", ["child_id"])
    op.create_index("ix_care_child_start", "care_events", ["child_id", "start_at"])

    op.create_table(
        "growth_records",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("measured_on", sa.Date, nullable=False),
        sa.Column("height_cm", sa.Float),
        sa.Column("weight_kg", sa.Float),
        sa.Column("head_cm", sa.Float),
    )
    op.create_index("ix_growth_records_child_id", "growth_records", ["child_id"])

    op.create_table(
        "teeth",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.String(8), nullable=False),
        sa.Column("erupted_on", sa.Date),
        sa.UniqueConstraint("child_id", "code", name="uq_tooth"),
    )
    op.create_index("ix_teeth_child_id", "teeth", ["child_id"])

    op.create_table(
        "notes",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("on_date", sa.Date, nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="note"),
        sa.Column("text", sa.Text, nullable=False),
        _ts("created_at", nullable=False, default_now=True),
    )
    op.create_index("ix_notes_child_id", "notes", ["child_id"])

    op.create_table(
        "special_days",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("on_date", sa.Date, nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("note", sa.Text),
        sa.UniqueConstraint("child_id", "on_date", "kind", name="uq_special_day"),
    )
    op.create_index("ix_special_days_child_id", "special_days", ["child_id"])

    op.create_table(
        "day_ratings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("on_date", sa.Date, nullable=False),
        sa.Column("part", sa.String(8), nullable=False),
        sa.Column("rating", sa.String(8), nullable=False),
        sa.UniqueConstraint("child_id", "user_id", "on_date", "part", name="uq_day_rating"),
    )
    op.create_index("ix_day_ratings_child_id", "day_ratings", ["child_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("child_id", sa.Integer, sa.ForeignKey("children.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        _ts("due_at", nullable=False),
        _ts("sent_at"),
        sa.Column("cancelled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("dedupe_key", sa.String(128), nullable=False, unique=True),
        sa.Column("payload", JSONB, nullable=False, server_default="{}"),
        _ts("created_at", nullable=False, default_now=True),
    )
    op.create_index("ix_notifications_due", "notifications", ["sent_at", "due_at"])

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("plan", sa.String(16), nullable=False),
        _ts("starts_at", nullable=False),
        _ts("ends_at", nullable=False),
        sa.Column("stars", sa.Integer),
        sa.Column("charge_id", sa.String(128), unique=True),
        _ts("created_at", nullable=False, default_now=True),
    )
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])

    op.create_table(
        "referrals",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("referrer_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("referred_id", sa.BigInteger, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("rewarded", sa.Boolean, nullable=False, server_default=sa.false()),
        _ts("created_at", nullable=False, default_now=True),
    )
    op.create_index("ix_referrals_referrer_id", "referrals", ["referrer_id"])


def downgrade() -> None:
    for table in (
        "referrals", "subscriptions", "notifications", "day_ratings", "special_days", "notes", "teeth",
        "growth_records", "care_events", "night_wakings", "sleep_sessions", "invites", "memberships",
    ):
        op.drop_table(table)
    op.drop_constraint("fk_users_active_child", "users", type_="foreignkey")
    op.drop_table("children")
    op.drop_table("users")
