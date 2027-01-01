"""Модель данных «Дрёмы».

Дневник = ребёнок (Child). У дневника есть создатель и участники (Membership).
Все метки времени — timestamptz (UTC).
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _now_col():
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


DEFAULT_NOTIFY = {
    "put_down": True,        # «пора укладывать»
    "put_down_lead": 15,     # за сколько минут (5/10/15/20/30/45)
    "forgot": True,          # «не забыли отметить?»
    "settling_long": True,   # «укладываете уже 25+ минут»
    "long_nap": True,        # «дневной сон затянулся»
    "good_morning": True,    # «доброе утро»
    "no_marks": True,        # «нет отметок»
    "family": True,          # тихие сообщения об отметках других участников
    "morning_summary": True, # утреннее сообщение после ночи
    "polls": True,           # опросы «как прошёл день / ночь»
}


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram user id
    first_name: Mapped[str] = mapped_column(String(128), default="")
    username: Mapped[str | None] = mapped_column(String(64))
    active_child_id: Mapped[int | None] = mapped_column(
        ForeignKey("children.id", ondelete="SET NULL", use_alter=True, name="fk_users_active_child")
    )
    quiet_hours: Mapped[str] = mapped_column(String(8), default="22-7")  # 22-7 | 23-6 | 21-8 | off
    notify_all_off: Mapped[bool] = mapped_column(Boolean, default=False)
    theme: Mapped[str] = mapped_column(String(8), default="auto")  # light | dark | auto
    prefs: Mapped[dict] = mapped_column(JSONB, default=dict)  # скрытые виджеты и пр.
    referral_code: Mapped[str] = mapped_column(String(16), unique=True)
    referred_by_id: Mapped[int | None] = mapped_column(BigInteger)
    onboarding_done: Mapped[bool] = mapped_column(Boolean, default=False)
    expecting: Mapped[bool] = mapped_column(Boolean, default=False)
    pinned_message_id: Mapped[int | None] = mapped_column(BigInteger)
    pinned_text: Mapped[str | None] = mapped_column(Text)
    pinned_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    keyboard_mode: Mapped[str] = mapped_column(String(8), default="day")
    created_at: Mapped[datetime] = _now_col()

    memberships: Mapped[list[Membership]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Child(Base):
    __tablename__ = "children"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str | None] = mapped_column(String(64))
    gender: Mapped[str | None] = mapped_column(String(1))  # m | f
    birth_date: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)  # ПДР
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Moscow")
    city: Mapped[str | None] = mapped_column(String(128))
    goals: Mapped[list] = mapped_column(JSONB, default=list)
    # Обычный отбой / подъём: минуты от полуночи; None = «не знаю, посчитай сам»
    bedtime_from: Mapped[int | None] = mapped_column(Integer)
    bedtime_to: Mapped[int | None] = mapped_column(Integer)
    wake_from: Mapped[int | None] = mapped_column(Integer)
    wake_to: Mapped[int | None] = mapped_column(Integer)
    # Режим дня: {"desired_wake": 480, "desired_bedtime": 1230, "naps": 3, "strict": false}
    regime: Mapped[dict] = mapped_column(JSONB, default=dict)
    photo_path: Mapped[str | None] = mapped_column(String(256))
    photo_file_id: Mapped[str | None] = mapped_column(String(256))
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = _now_col()

    memberships: Mapped[list[Membership]] = relationship(back_populates="child", cascade="all, delete-orphan")


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("child_id", "user_id", name="uq_membership"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16), default="member")  # creator | member
    notify: Mapped[dict] = mapped_column(JSONB, default=lambda: dict(DEFAULT_NOTIFY))
    joined_at: Mapped[datetime] = _now_col()

    child: Mapped[Child] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")


class Invite(Base):
    __tablename__ = "invites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token: Mapped[str] = mapped_column(String(32), unique=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"))
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = _now_col()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_count: Mapped[int] = mapped_column(Integer, default=0)


class SleepSession(Base):
    __tablename__ = "sleep_sessions"
    __table_args__ = (Index("ix_sleep_child_start", "child_id", "start_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8), default="day")  # day | night | evening
    settle_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(16), default="bot")  # bot | app | text | import | seed
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _now_col()

    wakings: Mapped[list[NightWaking]] = relationship(
        back_populates="sleep", cascade="all, delete-orphan", order_by="NightWaking.start_at", lazy="selectin"
    )


class NightWaking(Base):
    __tablename__ = "night_wakings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sleep_id: Mapped[int] = mapped_column(ForeignKey("sleep_sessions.id", ondelete="CASCADE"), index=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    short: Mapped[bool] = mapped_column(Boolean, default=False)

    sleep: Mapped[SleepSession] = relationship(back_populates="wakings")


CARE_TYPES = (
    "breast_left", "breast_right", "bottle", "solid",
    "diaper_wet", "diaper_dirty", "diaper_mixed",
    "walk", "bath", "pump", "medicine",
)


class CareEvent(Base):
    __tablename__ = "care_events"
    __table_args__ = (Index("ix_care_child_start", "child_id", "start_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(16))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    amount_ml: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)  # прикорм: {"food": "кабачок", "grams": 30}
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _now_col()


class GrowthRecord(Base):
    __tablename__ = "growth_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    measured_on: Mapped[date] = mapped_column(Date)
    height_cm: Mapped[float | None] = mapped_column(Float)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    head_cm: Mapped[float | None] = mapped_column(Float)


class Tooth(Base):
    __tablename__ = "teeth"
    __table_args__ = (UniqueConstraint("child_id", "code", name="uq_tooth"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(8))  # напр. "UR1" — верхний правый центральный резец
    erupted_on: Mapped[date | None] = mapped_column(Date)


class Note(Base):
    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    on_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(16), default="note")  # note | milestone
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _now_col()


class AlbumPhoto(Base):
    """Фотоальбом: одно фото на каждый месяц жизни, 0 — рождение, 36 — три года."""
    __tablename__ = "album_photos"
    __table_args__ = (UniqueConstraint("child_id", "month", name="uq_album_month"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"))
    month: Mapped[int] = mapped_column(SmallInteger)
    file: Mapped[str] = mapped_column(String(64))  # имя без расширения, см. services/photos.py
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _now_col()


SPECIAL_KINDS = ("sick", "teeth", "trip", "vaccine", "leap")


class SpecialDay(Base):
    __tablename__ = "special_days"
    __table_args__ = (UniqueConstraint("child_id", "on_date", "kind", name="uq_special_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    on_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(Text)


class DayRating(Base):
    __tablename__ = "day_ratings"
    __table_args__ = (UniqueConstraint("child_id", "user_id", "on_date", "part", name="uq_day_rating"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    on_date: Mapped[date] = mapped_column(Date)
    part: Mapped[str] = mapped_column(String(8))  # day | night
    rating: Mapped[str] = mapped_column(String(8))  # calm | medium | hard


class Notification(Base):
    """Очередь уведомлений. dedupe_key не даёт отправить одну подсказку дважды."""

    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_due", "sent_at", "due_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("children.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    dedupe_key: Mapped[str] = mapped_column(String(128), unique=True)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = _now_col()


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan: Mapped[str] = mapped_column(String(16))  # trial | month | year | referral
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    stars: Mapped[int | None] = mapped_column(Integer)
    charge_id: Mapped[str | None] = mapped_column(String(128), unique=True)
    created_at: Mapped[datetime] = _now_col()


class Referral(Base):
    __tablename__ = "referrals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    referrer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    referred_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    rewarded: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _now_col()
