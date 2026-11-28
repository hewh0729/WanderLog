"""Date-specific exchange rates for travel expense conversion."""

import json
import re
import ssl
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import lru_cache
from time import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo

import certifi


CURRENCIES = {"USD": "美元", "JPY": "日元", "EUR": "欧元", "HKD": "港币", "TWD": "新台币"}
URL = "https://api.frankfurter.dev/v2/rates"
TLS_CONTEXT = ssl.create_default_context(cafile=certifi.where())
CURRENCY_MARKS = {
    "USD": r"\bUSD\b|美元|美金|US\$",
    "JPY": r"\bJPY\b|日[元圆圓]|円",
    "EUR": r"\bEUR\b|欧元|歐元|€",
    "HKD": r"\bHKD\b|HK\s*\$|港[币幣元圆圓]",
    "TWD": r"\b(?:TWD|NTD)\b|NT\s*\$|[台臺][币幣元圆圓]",
}


def rate_source(currency):
    return "Frankfurter · 香港金融管理局" if currency == "TWD" else "Frankfurter · 欧洲央行"


def identify_currency(text):
    found = [code for code, pattern in CURRENCY_MARKS.items() if re.search(pattern, text, re.I)]
    return found[0] if len(found) == 1 else ""


@lru_cache(maxsize=512)
def _fetch_rate(currency, day, cache_period):
    query = urlencode({
        "base": currency, "quotes": "CNY", "providers": "HKMA" if currency == "TWD" else "ECB",
        "from": (day - timedelta(days=14)).isoformat(), "to": day.isoformat(),
    })
    try:
        with urlopen(f"{URL}?{query}", timeout=8, context=TLS_CONTEXT) as response:
            rows = json.load(response, parse_float=Decimal)
        if not isinstance(rows, list):
            raise ValueError
        matches = []
        for row in rows:
            if row["base"] != currency or row["quote"] != "CNY":
                continue
            quoted = date.fromisoformat(row["date"])
            rate = Decimal(str(row["rate"]))
            if day - timedelta(days=14) <= quoted <= day and rate.is_finite() and rate > 0:
                matches.append((quoted, rate))
    except (URLError, OSError, ValueError, TypeError, KeyError, InvalidOperation) as error:
        raise ValueError("暂时无法获取汇率，可以稍后重试或手动填写人民币金额。") from error
    if not matches:
        raise ValueError("消费日期及之前 14 天内没有该币种的报价，请手动填写人民币金额。")
    return max(matches, key=lambda pair: pair[0])


def exchange_rate(currency, day):
    if currency not in CURRENCIES:
        raise ValueError("目前支持美元、日元、欧元、港币和新台币。")
    if day > datetime.now(ZoneInfo("Asia/Shanghai")).date():
        raise ValueError("未来日期还没有汇率，请选择今天或更早的消费日期。")
    return _fetch_rate(currency, day, int(time() // 1800))


def convert_to_yuan(amount, rate):
    try:
        original = Decimal(str(amount).strip().replace(",", ""))
    except InvalidOperation as error:
        raise ValueError("请输入有效的外币金额。") from error
    if not original.is_finite() or not Decimal("0.01") <= original <= Decimal("999999999"):
        raise ValueError("外币金额须在 0.01 至 999,999,999 之间。")
    result = (original * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if not Decimal("0.01") <= result <= Decimal("999999.99"):
        raise ValueError("换算结果超出可记录的人民币金额范围。")
    return result


def conversion_note(currency, amount, quoted, rate):
    return f"原币 {amount} {currency}，1 {currency} = {rate:f} CNY（{quoted.isoformat()}，{rate_source(currency)}）"



def compact_conversion_notes(notes):
    """Remove the legacy quote-date and provider suffix from generated notes."""
    return re.sub(
        r"^(原币 [^\n]+ CNY)（\d{4}-\d{2}-\d{2}，Frankfurter · (?:欧洲央行|香港金融管理局)）$",
        r"\1",
        notes,
        flags=re.MULTILINE,
    )
