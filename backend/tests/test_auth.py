import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

import pytest

from app.api.auth import InitDataError, validate_init_data

TOKEN = "123456:TEST-token"


def make_init_data(token: str = TOKEN, auth_date: int | None = None, **extra) -> str:
    fields = {"auth_date": str(auth_date or int(time.time())), "query_id": "AAH",
              "user": json.dumps({"id": 42, "first_name": "Света", "username": "sveta"}, ensure_ascii=False), **extra}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def test_valid_init_data():
    data = validate_init_data(make_init_data(), TOKEN)
    assert data["user"]["id"] == 42
    assert data["user"]["first_name"] == "Света"


def test_wrong_token_rejected():
    with pytest.raises(InitDataError):
        validate_init_data(make_init_data(), "999:other")


def test_tampered_rejected():
    raw = make_init_data().replace("%D0%A1%D0%B2%D0%B5%D1%82%D0%B0", "Hacker")
    with pytest.raises(InitDataError):
        validate_init_data(raw, TOKEN)


def test_expired_rejected():
    raw = make_init_data(auth_date=int(time.time()) - 30 * 24 * 3600)
    with pytest.raises(InitDataError):
        validate_init_data(raw, TOKEN)


def test_missing_hash():
    with pytest.raises(InitDataError):
        validate_init_data("auth_date=1&user=%7B%7D", TOKEN)
