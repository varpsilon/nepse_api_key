from app.envelope import ok, error
from app.errors import ApiError, UpstreamError


def test_ok_envelope():
    c = ok({"x": 1})
    assert c["success"] is True
    assert c["code"] == "SUCCESS"
    assert c["data"] == {"x": 1}
    assert c["mask"] is None
    assert "message" in c


def test_error_envelope():
    c = error("INVALID_SYMBOL", "bad")
    assert c["success"] is False
    assert c["code"] == "INVALID_SYMBOL"
    assert c["data"] is None
    assert c["mask"] is None


def test_api_error_to_dict():
    err = ApiError(400, "INVALID_TIME", "bad time")
    d = err.to_dict()
    assert d["success"] is False
    assert d["code"] == "INVALID_TIME"
    assert d["message"] == "bad time"
    assert d["mask"] is None


def test_upstream_error_status():
    err = UpstreamError("UPSTREAM_ERROR", "boom", 503)
    assert err.status == 503
    assert err.code == "UPSTREAM_ERROR"
