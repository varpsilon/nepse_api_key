import pytest
from app.errors import UpstreamError
from app.upstream import unwrap_data


def test_unwrap_data_success():
    assert unwrap_data({"success": True, "code": "SUCCESS", "data": {"x": 1}, "mask": None}) == {"x": 1}


def test_unwrap_data_pass_through_raw():
    assert unwrap_data({"foo": "bar"}) == {"foo": "bar"}


def test_unwrap_data_error():
    with pytest.raises(UpstreamError) as e:
        unwrap_data({"success": False, "code": "NOT_FOUND", "message": "nope", "data": None})
    assert e.value.code == "NOT_FOUND"
