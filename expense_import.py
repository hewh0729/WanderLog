"""Parse pasted expense lists and Markdown tables without a network call."""

import re
import unicodedata
from datetime import date
from decimal import Decimal, InvalidOperation

from exchange_rates import identify_currency
from receipt_ocr import FOREIGN

MAX_TEXT = 50_000
MAX_ROWS = 200
CATEGORIES = ("交通", "住宿", "餐饮", "门票", "购物", "其他")
CATEGORY_WORDS = {
    "交通": r"交通|地铁|公交|高铁|火车|机票|车票|打车|出租|停车|油费|过路费",
    "住宿": r"住宿|酒店|宾馆|旅馆|民宿|房费",
    "餐饮": r"餐饮|早餐|午餐|晚餐|吃饭|餐费|咖啡|奶茶|拉面|烧烤|点心|生煎|火锅",
    "门票": r"门票|入场|景区|博物馆票",
    "购物": r"购物|伴手礼|纪念品|特产",
}
DATE = re.compile(r"(?<!\d)(?:(\d{4})[-/.年])?(\d{1,2})(?:[-/]|月)(\d{1,2})日?(?![\d:.])")
MONEY = re.compile(
    r"(?<![\d.,+\-])(?P<currency>(?:HK|NT)\s*\$|[¥$€£₩]|(?:CNY|RMB|USD|EUR|JPY|HKD|TWD|NTD|GBP|SGD|KRW|AUD|CAD)\s*)?\s*"
    r"(?P<number>\d{1,3}(?:,\d{3})+|\d+)(?P<decimal>\.\d{1,2})?"
    r"\s*(?P<unit>人民币|日元|港[币幣元圆圓]|(?:新)?[台臺][币幣元圆圓]|美元|欧元|英镑|元|円)?(?![\d.,:/%\-])",
    re.I,
)
TOTAL = re.compile(r"^(?:总计|合计|共计|小计|总额|总金额|总消费|累计消费|subtotal|total)\b|^(?:总计|合计|共计|小计|总额|总金额|总消费|累计消费)", re.I)


def _clean(value):
    return unicodedata.normalize("NFKC", value.replace("**", "").replace("`", "")).strip()


def _read_date(value, anchor):
    match = DATE.search(value)
    if not match:
        return anchor, value, False
    year, month, day = match.groups()
    try:
        parsed = date(int(year) if year else anchor.year, int(month), int(day))
    except ValueError:
        return anchor, value, False
    return parsed, (value[:match.start()] + " " + value[match.end():]).strip(), True


def _category(title, explicit=""):
    if explicit in CATEGORIES:
        return explicit
    return next((key for key, pattern in CATEGORY_WORDS.items() if re.search(pattern, title)), "其他")


def amount_to_cents(value):
    try:
        amount = Decimal(str(value).strip().replace(",", ""))
    except InvalidOperation as error:
        raise ValueError("请输入有效的人民币金额。") from error
    if not amount.is_finite() or not Decimal("0.01") <= amount <= Decimal("999999.99"):
        raise ValueError("金额须在 0.01 至 999,999.99 元之间。")
    cents = amount * 100
    if cents != cents.to_integral_value():
        raise ValueError("金额最多保留两位小数。")
    return int(cents)


def _price(value, allow_bare=False):
    matches = [
        match for match in MONEY.finditer(value)
        if match["currency"] or match["unit"] or match["decimal"]
    ]
    if not matches and allow_bare:
        match = re.search(rf"{MONEY.pattern}\s*$", value, re.I)
        if match:
            matches.append(match)
    return matches[-1] if matches else None


def _entry(title, price, day, explicit_category="", notes="", source=""):
    title = title.strip(" :：-—，,、。")
    if not title or TOTAL.search(title) or not any(letter.isalpha() for letter in title):
        return None
    currency = identify_currency(source)
    foreign = bool(currency or FOREIGN.search(source))
    amount = (price["number"] + (price["decimal"] or "")).replace(",", "")
    return {
        "项目": title[:100],
        "日期": day.isoformat(),
        "分类": _category(title, explicit_category),
        "人民币金额": "" if foreign else amount,
        "备注": notes,
        "外币原文": source[:160] if foreign else "",
        "原币种": currency,
        "原币金额": amount if currency else "",
        "换算消费日期": "",
        "换算金额": "",
        "汇率说明": "",
    }


def parse_expense_text(text, fallback_day):
    if not text.strip():
        raise ValueError("请先粘贴消费清单。")
    if len(text) > MAX_TEXT:
        raise ValueError("文字太长，请分批导入。")

    entries = []
    skipped = []
    columns = []
    day = fallback_day
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("```"):
            continue
        if raw.lstrip().startswith("#"):
            heading = raw.lstrip("# ").strip()
            if DATE.match(heading):
                day, _, _ = _read_date(heading, day)
            continue

        if raw.strip().startswith("|"):
            cells = [_clean(cell) for cell in raw.strip().strip("|").split("|")]
            if all(re.fullmatch(r"[-: ]*", cell) for cell in cells):
                continue
            if any(value in {"消费项目", "项目", "名称", "支出项目"} for value in cells) and any(
                value.startswith("金额") or value in {"价格", "消费金额"} for value in cells
            ):
                columns = cells
                continue
            if not columns:
                skipped.append(raw[:160])
                continue

            # Map each row to the named table columns; honor the most recent date.
            row = dict(zip(columns, cells))
            date_text = row.get("消费日期", row.get("日期", ""))
            if date_text:
                day, _, has_date = _read_date(date_text, day)
                if not has_date:
                    skipped.append(raw[:160])
                    continue
            title = row.get("消费项目", row.get("项目", row.get("名称", row.get("支出项目", ""))))
            amount_heading = next(
                (key for key in row if key.startswith("金额") or key in {"价格", "消费金额"}), ""
            )
            amount = row.get(amount_heading, "")
            currency = row.get("币种", row.get("货币", ""))
            price = _price(amount, allow_bare=True)
            entry = _entry(title, price, day, row.get("分类", ""), row.get("备注", ""), f"{currency} {amount_heading if FOREIGN.search(amount_heading) or identify_currency(amount_heading) else ''} {amount}".strip()) if price else None
            if entry:
                entries.append(entry)
            elif not TOTAL.search(title):
                skipped.append(raw[:160])
            continue

        for raw_part in re.split(r"[；;。]|(?<!\d)，|，(?!\d)", raw):
            part = re.sub(r"^\s*(?:[-*+]\s+|\d+[.)、]\s+)", "", _clean(raw_part))
            day, part, _ = _read_date(part, day)
            part = part.strip(" :：-—")
            if not part or TOTAL.search(part):
                continue
            price = _price(part, allow_bare=True)
            if not price:
                skipped.append(part[:160])
                continue
            title = part[:price.start()].strip()
            title = re.sub(r"\b(?:CNY|RMB|USD|EUR|JPY|HKD)\s*$|(?:花费|花了|支付|实付)\s*[:：]?\s*$", "", title, flags=re.I)
            entry = _entry(title, price, day, notes=part[price.end():].strip(), source=part)
            if entry:
                entries.append(entry)
            else:
                skipped.append(part[:160])

    if len(entries) > MAX_ROWS:
        raise ValueError("单次最多导入 200 笔，请把清单拆成几段。")
    return entries, skipped
