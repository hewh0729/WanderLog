import json
import re
import subprocess
import sys
import unicodedata
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError


TOTAL = re.compile(
    r"实付|實付|实收|實收|已付|支付金额|付款金额|应付|應付|合[计計]|总[额額]|[总總]计|"
    r"grand\s+total|amount\s+(?:paid|due)|(?<!sub\s)\btotal\b",
    re.I,
)
PAID = re.compile(r"实付|實付|实收|實收|已付|支付金额|付款金额|amount\s+paid", re.I)
EXCLUDED = re.compile(r"小[计計]|subtotal|sub total|找零|折扣|优惠|change\b|discount\b|tax\b|税额", re.I)
FOREIGN = re.compile(r"[$€£₩]|\b(?:USD|EUR|JPY|HKD|TWD|NTD|GBP|SGD|KRW|AUD|CAD)\b|日[元圆圓]|美金|歐元|港[币幣元圆圓]|[台臺][币幣元圆圓]|美元|欧元|英镑|円", re.I)
PRICE = re.compile(
    r"(?<![\d.,/\-])(?P<currency>[¥$€£₩])?\s*"
    r"(?P<number>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)"
    r"\s*(?P<unit>[元円])?(?![\d.,/:%\-])"
)


def _merge_lines(observations):
    groups = []
    for item in sorted(observations, key=lambda row: -row["y"]):
        if groups and abs(groups[-1][0]["y"] - item["y"]) <= min(groups[-1][0]["height"], item["height"]) * 0.45:
            groups[-1].append(item)
        else:
            groups.append([item])
    return [" ".join(item["text"] for item in sorted(group, key=lambda row: row["x"]))
            for group in groups]


def extract_amounts(lines):
    normalized = [unicodedata.normalize("NFKC", line).strip() for line in lines if line.strip()]
    foreign = any(FOREIGN.search(line) for line in normalized)
    candidates = {}
    for index, line in enumerate(normalized):
        total = bool(TOTAL.search(line)) and not EXCLUDED.search(line)
        previous_total = (
            index > 0 and TOTAL.search(normalized[index - 1])
            and not EXCLUDED.search(normalized[index - 1])
            and not re.search(r"\d", normalized[index - 1])
            and re.fullmatch(r"(?:[¥$€£₩]\s*)?[\d,.]+\s*[元円]?", line)
        )
        for match in PRICE.finditer(line):
            number = match["number"]
            currency = match["currency"] or match["unit"]
            if not (total or previous_total or currency or "." in number):
                continue
            cents = int(Decimal(number.replace(",", "")) * 100)
            if not 0 < cents <= 99_999_999:
                continue
            source = normalized[index - 1] if previous_total else line
            score = 6 if PAID.search(source) else 4 if total or previous_total else 0
            score += 2 if currency else 1 if "." in number else 0
            if EXCLUDED.search(line):
                score = -1
            if cents not in candidates or score > candidates[cents][0]:
                candidates[cents] = (score, line)

    values = sorted(candidates, key=lambda cents: -candidates[cents][0])
    return [(cents, candidates[cents][1]) for cents in values[:12]], foreign



ITEM_LABEL = re.compile(r"^(?:消费项目|商品名称|品名|项目名称|商品|项目|description|item)\s*[:：]\s*(.+)", re.I)
MERCHANT_LABEL = re.compile(r"^(?:商户名称|商户|商家|收款方|店名|merchant|store)\s*[:：]\s*(.+)", re.I)
OTHER_LABEL = re.compile(
    r"订单|编号|日期|时间|单价|数量|支付方式|流水|收据|发票|票据|地址|电话|交易|"
    r"receipt|invoice|date\b|order\b|payment\b|phone\b|address\b|quantity\b|price\b",
    re.I,
)


def _title_text(line):
    prices = [
        match for match in PRICE.finditer(line)
        if match["currency"] or match["unit"] or "." in match["number"]
    ]
    if prices:
        line = line[:prices[0].start()]
    line = re.sub(r"\s+(?:[x×]\s*)?\d+\s*$", "", line).strip(" ：:-—|")
    return line[:100] if any(character.isalpha() for character in line) else ""


def extract_title(lines):
    normalized = [unicodedata.normalize("NFKC", line).strip() for line in lines if line.strip()]
    for pattern in (ITEM_LABEL, MERCHANT_LABEL):
        for line in normalized:
            match = pattern.match(line)
            if match and (title := _title_text(match[1])):
                return title

    headers = []
    for line in normalized:
        if TOTAL.search(line) or EXCLUDED.search(line) or OTHER_LABEL.search(line):
            continue
        title = _title_text(line)
        if title and title != line:
            return title
        if title and len(headers) < 4:
            headers.append(title)
    return headers[0] if headers else ""


def recognize_receipt(upload):
    if sys.platform != "darwin":
        raise ValueError("票据识别目前需要在 macOS 上运行 WanderLog。")
    if upload.size > 10 * 1024 * 1024:
        raise ValueError("图片不能超过 10 MB。")

    output = BytesIO()
    try:
        with Image.open(BytesIO(upload.getvalue())) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > 25_000_000:
                raise ValueError("请选择不超过 2500 万像素的 JPG、PNG 或 WebP 图片。")
            image = ImageOps.exif_transpose(image)
            image.thumbnail((3200, 3200))
            image.convert("RGB").save(output, format="PNG")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as error:
        raise ValueError("无法读取图片，请换一张清晰的票据图。") from error

    script = Path(__file__).with_name("receipt_vision.swift")
    try:
        result = subprocess.run(
            ["/usr/bin/swift", str(script)],
            input=output.getvalue(), capture_output=True, check=True, timeout=40,
        )
        lines = _merge_lines(json.loads(result.stdout))
        candidates, foreign = extract_amounts(lines)
        return candidates, foreign, extract_title(lines)
    except subprocess.TimeoutExpired as error:
        raise ValueError("识别超时，请尝试上传更小或更清晰的图片。") from error
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        raise ValueError("票据识别暂不可用，请检查本机的 macOS 和 Swift 工具。") from error
