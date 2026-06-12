import json
from json import JSONDecodeError
import re
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

EASTMONEY_FUND_SNAPSHOT_URL = "https://fundgz.1234567.com.cn/js/{fund_code}.js"
EASTMONEY_FUND_HISTORY_URL = "https://api.fund.eastmoney.com/f10/lsjz"
DEFAULT_FUND_CODES = ("110022", "161725", "320007")
REQUEST_TIMEOUT_SECONDS = 6

_JSONP_PATTERN = re.compile(r"^[^(]*\((.*)\)\s*;?\s*$", re.DOTALL)
_TAG_PATTERN = re.compile(r"<[^>]+>")


class FundDataError(RuntimeError):
    """Raised when a remote fund provider response cannot be loaded."""


def normalize_fund_codes(raw_codes: str | None) -> list[str]:
    if not raw_codes:
        return list(DEFAULT_FUND_CODES)

    normalized_codes = []
    for item in re.split(r"[，,\s]+", raw_codes):
        code = item.strip()
        if not code:
            continue
        if not re.fullmatch(r"\d{6}", code):
            continue
        if code not in normalized_codes:
            normalized_codes.append(code)

    return normalized_codes or list(DEFAULT_FUND_CODES)


def load_fund_trends(fund_codes: list[str], history_days: int = 20) -> list[dict]:
    return [load_fund_trend(code, history_days=history_days) for code in fund_codes]


def load_fund_trend(fund_code: str, history_days: int = 20) -> dict:
    snapshot = _fetch_fund_snapshot(fund_code)
    history = _fetch_fund_history(fund_code, history_days=history_days)
    latest_history = history[0] if history else {}

    current_net_value = _to_float(snapshot.get("dwjz"))
    estimated_net_value = _to_float(snapshot.get("gsz"))
    estimate_growth_rate = _to_float(snapshot.get("gszzl"))
    daily_growth_rate = _to_float(latest_history.get("growth_rate"))
    previous_net_value = _to_float(history[1].get("net_value")) if len(history) > 1 else None
    growth_amount = None
    if current_net_value is not None and previous_net_value is not None:
        growth_amount = round(current_net_value - previous_net_value, 4)

    trend_points = list(reversed(history))
    return {
        "code": fund_code,
        "name": snapshot.get("name") or latest_history.get("name") or f"基金 {fund_code}",
        "current_net_value": current_net_value,
        "estimated_net_value": estimated_net_value,
        "estimate_growth_rate": estimate_growth_rate,
        "daily_growth_rate": daily_growth_rate,
        "growth_amount": growth_amount,
        "net_value_date": snapshot.get("jzrq") or latest_history.get("date") or "",
        "estimate_time": snapshot.get("gztime") or "",
        "history": trend_points,
    }


def parse_snapshot_jsonp(payload: str) -> dict:
    match = _JSONP_PATTERN.match(payload.strip())
    if not match:
        raise FundDataError("基金实时估值响应格式不正确。")
    try:
        return json.loads(match.group(1))
    except JSONDecodeError as exc:
        raise FundDataError("基金实时估值响应内容不正确。") from exc


def parse_history_rows(payload: dict) -> list[dict]:
    rows = payload.get("Data", {}).get("LSJZList", [])
    parsed_rows = []
    for row in rows:
        parsed_rows.append(
            {
                "date": str(row.get("FSRQ") or ""),
                "net_value": _to_float(row.get("DWJZ")),
                "accumulated_value": _to_float(row.get("LJJZ")),
                "growth_rate": _to_float(_strip_tags(row.get("JZZZL"))),
            }
        )
    return parsed_rows


def _fetch_fund_snapshot(fund_code: str) -> dict:
    url = EASTMONEY_FUND_SNAPSHOT_URL.format(fund_code=fund_code)
    response_text = _http_get_text(f"{url}?rt={int(time.time() * 1000)}")
    return parse_snapshot_jsonp(response_text)


def _fetch_fund_history(fund_code: str, history_days: int) -> list[dict]:
    params = urlencode(
        {
            "fundCode": fund_code,
            "pageIndex": 1,
            "pageSize": max(5, min(90, history_days)),
        }
    )
    response_text = _http_get_text(
        f"{EASTMONEY_FUND_HISTORY_URL}?{params}",
        headers={"Referer": "https://fundf10.eastmoney.com/"},
    )
    try:
        payload = json.loads(response_text)
    except JSONDecodeError as exc:
        raise FundDataError("基金历史净值响应内容不正确。") from exc
    return parse_history_rows(payload)


def _http_get_text(url: str, headers: dict | None = None) -> str:
    request_headers = {
        "User-Agent": "Mozilla/5.0 fund-trend-local-viewer/1.0",
        "Accept": "application/json,text/javascript,*/*;q=0.8",
    }
    request_headers.update(headers or {})
    request = Request(url, headers=request_headers)
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            return response.read().decode("utf-8")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise FundDataError("基金数据源暂时不可用，请稍后刷新重试。") from exc


def _strip_tags(value: object) -> str:
    return _TAG_PATTERN.sub("", str(value or "")).strip()


def _to_float(value: object) -> float | None:
    text = _strip_tags(value)
    if not text or text == "--":
        return None
    try:
        return float(Decimal(text.replace("%", "")))
    except (InvalidOperation, ValueError):
        return None


def format_provider_timestamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
