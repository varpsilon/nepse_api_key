import pytest
from app.errors import ApiError
from app.validation import (
    require_enum, require_int, require_bool, require_date, short_symbol
)


def test_require_enum_case_insensitive():
    assert require_enum("1w", {"1W", "1M"}, "time") == "1W"
    assert require_enum("  1M ", {"1W", "1M"}, "time") == "1M"


def test_require_enum_rejects():
    with pytest.raises(ApiError) as exc:
        require_enum("9W", {"1W", "1M"}, "time")
    assert exc.value.status == 400
    assert exc.value.code == "INVALID_PARAM"


def test_require_int_bounds():
    assert require_int("10", "top", minimum=1, maximum=100) == 10
    with pytest.raises(ApiError):
        require_int("1000", "top", minimum=1, maximum=100)
    with pytest.raises(ApiError):
        require_int("abc", "top", minimum=1, maximum=100)


def test_require_bool():
    assert require_bool("true", "IsEvent") is True
    assert require_bool("0", "IsEvent") is False
    with pytest.raises(ApiError):
        require_bool("maybe", "IsEvent")


def test_require_date_formats():
    assert require_date("2026-12-23", "date") == "2026-12-23"
    with pytest.raises(ApiError):
        require_date("23-12-2026", "date")


def test_short_symbol():
    assert short_symbol(" nabil ", "symbol") == "NABIL"
    with pytest.raises(ApiError):
        short_symbol("", "symbol")
