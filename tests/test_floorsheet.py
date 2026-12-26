import pytest
from app.services import floorsheet_service as fs


def _page(first_cid, last_cid):
    return [
        {
            "contractId": cid,
            "stockSymbol": "NABIL",
            "securityName": "Nabil Bank Limited",
            "buyerMemberId": "49",
            "sellerMemberId": "48",
            "contractQuantity": 1,
            "contractRate": 100.0,
            "contractAmount": 100.0,
            "businessDate": "2026-12-23T00:00:00Z",
            "tradeTime": "2026-12-23T14:59:59.0Z",
        }
        for cid in range(first_cid, last_cid - 1, -1)
    ]


@pytest.fixture
def fake_pages(monkeypatch):
    # 100 trades: page 0 has cids 100..71 (30 rows), page 1 has 70..1 (70 rows)
    pages = {
        0: _page(100, 71),
        1: _page(70, 1),
    }
    async def fake_get(date, page, page_size=500):
        content = pages.get(page, [])
        return {"content": content, "totalElements": 100, "totalPages": 2, "totalAmount": 10000.0, "totalQty": 100}

    monkeypatch.setattr(fs, "floorsheet_page", fake_get)
    return pages


@pytest.mark.asyncio
async def test_floorsheet_from_start(fake_pages):
    result = await fs.fetch_floorsheet("2026-12-23", None, 50)
    assert len(result["rows"]) == 50
    assert [r["contractId"] for r in result["rows"][:3]] == [100, 99, 98]
    assert result["lastId"] == 51
    assert result["hasMore"] is True


@pytest.mark.asyncio
async def test_floorsheet_cursor_points_older(fake_pages):
    # lastId=71 means we already have cids 100..71; next page starts at 70
    result = await fs.fetch_floorsheet("2026-12-23", 71, 10)
    assert [r["contractId"] for r in result["rows"]] == list(range(70, 60, -1))
    assert result["lastId"] == 61
    assert result["hasMore"] is True


@pytest.mark.asyncio
async def test_floorsheet_cursor_across_pages(fake_pages):
    # lastId=95 -> rows 94..71 (24 rows), then 70..(need 6 more)
    result = await fs.fetch_floorsheet("2026-12-23", 95, 30)
    assert [r["contractId"] for r in result["rows"][:2]] == [94, 93]
    assert result["rows"][-1]["contractId"] == 65
    assert len(result["rows"]) == 30
    assert result["hasMore"] is True


@pytest.mark.asyncio
async def test_floorsheet_cursor_on_last_trade(fake_pages):
    result = await fs.fetch_floorsheet("2026-12-23", 1, 5)
    assert result["rows"] == []
    assert result["hasMore"] is False
    assert result["lastId"] is None


@pytest.mark.asyncio
async def test_floorsheet_cursor_newer_than_newest(fake_pages):
    result = await fs.fetch_floorsheet("2026-12-23", 500, 3)
    assert [r["contractId"] for r in result["rows"]] == [100, 99, 98]
