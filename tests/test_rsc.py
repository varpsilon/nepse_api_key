import json
from app.rsc import extract_initial_data, extract_company_payload, extract_value, _rsc_stream


def _push(payload_obj):
    payload = json.dumps(payload_obj)
    # the RSC stream is JSON with embedded quotes
    push = f'self.__next_f.push([1,{json.dumps(payload)}])'
    return push


def test_extract_initial_data():
    html = _push({"initialData": {"date": "2026-12-23", "currentValue": 2573.58}})
    data = extract_initial_data(html, '"initialData":')
    assert data is not None
    assert data["date"] == "2026-12-23"


def test_extract_company_payload():
    data_payload = {
        "todaysPriceData": {"ltp": 555, "open": 551, "high": 555, "low": 550, "volume": 38719, "turnover": 21432655.7, "totalTrades": 274, "change": 3.5, "changePercent": 0.63, "prClose": 551.5, "time": "2026-12-23T14:59:58.899918"},
        "securityData": {"id": 1, "symbol": "NABIL", "name": "Nabil Bank Limited", "sectorCode": "BANKING"},
        "generalInfo": {"symbol": "NABIL", "name": "Nabil Bank Limited", "marketCap": 150000000000},
        "faqs": [],
        "dividendRightShareData": {},
        "sectorContext": {"rank": 1, "companyCount": 19},
        "titles": {},
    }
    html = _push(data_payload)
    data = extract_company_payload(html)
    assert data is not None
    assert data["todaysPriceData"]["ltp"] == 555
    assert data["securityData"]["symbol"] == "NABIL"
    assert data["generalInfo"]["marketCap"] == 150000000000


def test_extract_value():
    html = _push({"todaysPriceData": {"ltp": 555}})
    data = extract_value(_rsc_stream(html), ["todaysPriceData"])
    assert data is not None
    assert data["ltp"] == 555
