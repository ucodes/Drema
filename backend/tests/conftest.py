from datetime import date

import pytest

from app.core.norms import norm_for
from app.core.stats import build_days
from app.core.timeutil import local_dt
from app.demo.generator import generate

TZ = "Europe/Moscow"
TODAY = date(2026, 3, 10)
NOW = local_dt(TODAY, 18 * 60, TZ)


@pytest.fixture(scope="session")
def demo():
    return generate(NOW, TZ, days=30, seed=42)


@pytest.fixture(scope="session")
def demo_days(demo):
    return build_days(demo.sleeps, TZ, NOW)


@pytest.fixture(scope="session")
def norm3(demo):
    return norm_for(demo.birth, TODAY)
