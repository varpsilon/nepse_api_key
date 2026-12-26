from app.services.endpoints import page_meta, page_payload
from app.routers._helpers import paged_shape, require_top


def test_paged_shape():
    out = paged_shape([1, 2, 3], 2, 20, 50)
    assert out["content"] == [1, 2, 3]
    assert out["pageIndex"] == 2
    assert out["totalPages"] == 3
    assert out["hasPrevious"] is True
    assert out["hasNext"] is True


def test_require_top_default_and_bounds():
    assert require_top(None) == 10
    assert require_top("20") == 20
    from app.errors import ApiError
    import pytest
    with pytest.raises(ApiError):
        require_top("0")
    with pytest.raises(ApiError):
        require_top("101", maximum=100)


def test_page_meta_and_payload_robustness():
    assert page_meta(None)["totalItems"] == 0
    assert page_payload({"content": [1], "pageIndex": 1, "pageSize": 20, "totalItems": 10, "totalPages": 1, "hasPrevious": False, "hasNext": False}) == {"content": [1], "pageIndex": 1, "pageSize": 20, "totalItems": 10, "totalPages": 1, "hasPrevious": False, "hasNext": False}
