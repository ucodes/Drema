from functools import cached_property
from pathlib import Path

from pydantic import ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


def _ids(raw: str) -> frozenset[int]:
    return frozenset(int(p) for p in raw.split(",") if p.strip())


class Settings(BaseSettings):
    # env_ignore_empty: `DEV_AUTH_USER_ID=` (пусто, как в .env.example) иначе не парсится в int | None
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore", env_ignore_empty=True)

    bot_token: str = "000000:dev"
    bot_username: str = "drema_baby_bot"
    webapp_url: str = "http://localhost:8080"
    database_url: str = "postgresql+asyncpg://drema:drema@localhost:5432/drema"

    debug: bool = False
    dev_auth_user_id: int | None = None

    # Telegram ID администраторов через запятую: бессрочный бесплатный доступ и страница статистики
    admin_ids: str = ""
    # Кому подарен бессрочный доступ без страницы статистики (друзья, родные)
    free_ids: str = ""

    # Подписка (цены в Telegram Stars)
    price_month_stars: int = 250
    price_year_stars: int = 1990
    trial_days: int = 7
    referral_bonus_days: int = 3

    # Уведомления / закреп
    pin_min_interval_sec: int = 60
    pin_tick_minutes: int = 4
    hints_tick_seconds: int = 60

    media_dir: Path = BASE_DIR.parent / "media"
    norms_path: Path = BASE_DIR / "data" / "norms.yaml"

    @field_validator("admin_ids", "free_ids")
    @classmethod
    def _check_ids(cls, v: str, info: ValidationInfo) -> str:
        bad = [p for p in v.split(",") if p.strip() and not p.strip().isdecimal()]
        if bad:
            raise ValueError(f"{info.field_name.upper()}: нужны числовые Telegram ID через запятую, а не {', '.join(bad)}")
        return v

    @cached_property
    def admins(self) -> frozenset[int]:
        return _ids(self.admin_ids)

    @cached_property
    def free_users(self) -> frozenset[int]:
        return _ids(self.free_ids)

    @cached_property
    def webapp_is_https(self) -> bool:
        return self.webapp_url.startswith("https://")

    @property
    def terms_url(self) -> str:
        return f"{self.webapp_url.rstrip('/')}/legal/terms.html"

    @property
    def privacy_url(self) -> str:
        return f"{self.webapp_url.rstrip('/')}/legal/privacy.html"

    def webapp_link(self, path: str = "") -> str:
        """Ссылка на страницу Mini App (hash-роутинг)."""
        base = self.webapp_url.rstrip("/") + "/"
        return base + (f"#/{path.lstrip('/')}" if path else "")


settings = Settings()
