"""Extract itinerary fields and dated activities from Markdown or plain text."""

import re
from datetime import date, timedelta

FULL = r"(?<!\d)(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?(?!\d)"
SHORT = r"(?<![\d/.-])(\d{1,2})[-/.月](\d{1,2})日?(?![\d/.-])"
CLOCK = r"(?<!\d)([01]?\d|2[0-3])[:：]([0-5]\d)(?!\d)"
FIELD = r"^(行程名称|旅行名称|标题|目的地|出发日期|开始日期|结束日期|返程日期|日期范围|行程日期|旅行日期|日期|行程备注|备注|摘要)\s*[:：]?\s*(.+)$"
MAX_TEXT = 100_000
MAX_ACTIVITIES = 200


def _plain(line):
    return re.sub(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)、]\s+)", "", line).replace("**", "").strip()


def _date_in(text, anchor=None):
    match = re.search(FULL, text)
    if match:
        year, month, day = map(int, match.groups())
    elif anchor and (match := re.search(SHORT, text)):
        month, day = map(int, match.groups())
        year = anchor.year + int(anchor.month >= 10 and month <= 3)
    else:
        return None
    try:
        result = date(year, month, day)
    except ValueError:
        return None
    return result if 1900 <= year <= 2100 else None


def _activity(day, clock, title, place="", notes=""):
    title = title.strip(" ：:-—")
    if not day or not title:
        return None
    match = re.search(CLOCK, clock)
    at = f"{int(match[1]):02d}:{match[2]}" if match else None
    notes = " ".join(part for part in (notes.strip(), title[100:].strip(), place[150:].strip()) if part)
    return (day.isoformat(), at, title[:100], place.strip()[:150], notes)


def parse_itinerary(text, fallback_start=None, fallback_destination=""):
    if not text.strip():
        raise ValueError("请粘贴行程内容或上传 Markdown 文件。")
    if len(text) > MAX_TEXT:
        raise ValueError("内容过长，请保留本次行程的内容后再导入。")

    lines = text.splitlines()
    fields = {}
    heading = ""
    date_candidates = []
    first_text_line = next((_plain(line) for line in lines if _plain(line)), "")
    for raw in lines:
        line = _plain(raw)
        field = re.match(FIELD, line)
        if field:
            fields.setdefault(field[1], field[2].strip())
        if not heading and raw.lstrip().startswith("#") and line and not field:
            if not re.match(r"^(?:第\s*\d+\s*[天日]|Day\s*\d+|行程安排|每日安排|行程规划)$", line, re.I) and not _date_in(line):
                heading = line
        for match in re.finditer(FULL, line):
            if day := _date_in(match[0]):
                date_candidates.append(day)

    start = _date_in(fields.get("出发日期", fields.get("开始日期", "")))
    end = _date_in(fields.get("结束日期", fields.get("返程日期", "")), start)
    range_text = next((fields[key] for key in ("日期范围", "行程日期", "旅行日期", "日期") if key in fields), "")
    if range_text:
        pieces = re.split(r"\s*(?:至|到|—|–|~|～|\s+-\s+)\s*", range_text, maxsplit=1)
        start = start or _date_in(pieces[0], fallback_start)
        if len(pieces) > 1:
            end = end or _date_in(pieces[1], start)
    anchor = start or (min(date_candidates) if date_candidates else fallback_start)
    if not heading and re.fullmatch(r"[^：:|。]{2,40}(?:游|行程|计划|攻略)", first_text_line):
        heading = first_text_line
    title = next((fields[k] for k in ("行程名称", "旅行名称", "标题") if k in fields), heading)
    destination = fields.get("目的地", fallback_destination)
    if not destination and title:
        match = re.fullmatch(r"([㐀-鿿]{2,8}?)(?:周末)?(?:[一二两三四五六七八九十\d]+[日天])?游", title)
        if match:
            destination = match[1]

    activities = []
    unplaced = []
    prose = []
    columns = {}
    day = None
    for raw in lines:
        line = _plain(raw)
        if not line or re.match(FIELD, line):
            continue
        if raw.strip().startswith("|"):
            cells = [_plain(cell) for cell in raw.strip().strip("|").split("|")]
            if all(re.fullmatch(r"[-: ]+", cell) for cell in cells):
                continue
            if any(cell in {"安排名称", "活动", "安排", "行程安排", "项目", "事项"} for cell in cells):
                columns = {key: i for i, key in enumerate(cells)}
                continue
            if not columns:
                continue

            def cell(*keys):
                return next((cells[columns[key]] for key in keys if key in columns and columns[key] < len(cells)), "")

            label = cell("安排名称", "活动", "安排", "行程安排", "项目", "事项")
            day = _date_in(cell("日期", "出发日期"), anchor) or day
            entry = _activity(day, cell("时间", "开始时间"), label, cell("地点", "场所", "位置"), cell("备注", "说明"))
        else:
            dated = re.match(rf"^(?:{FULL}|{SHORT})", line)
            indexed = re.match(r"^(?:第\s*(\d+)\s*[天日]|Day\s*(\d+))", line, re.I)
            if dated or indexed:
                if dated:
                    day = _date_in(dated[0], anchor)
                    remainder = line[dated.end():]
                    range_end = re.match(r"^\s*(?:至|到|—|–|~|～|\s-)\s*(.+)$", remainder)
                    if range_end and (last_day := _date_in(range_end[1], day or anchor)):
                        start = start or day
                        end = end or last_day
                        continue
                    line = remainder.strip(" ：:—-")
                else:
                    explicit = _date_in(line, anchor)
                    day_number = int(indexed[1] or indexed[2])
                    if explicit:
                        day = explicit
                    elif anchor and 1 <= day_number <= (date(2100, 12, 31) - anchor).days + 1:
                        day = anchor + timedelta(days=day_number - 1)
                    else:
                        day = None
                    line = line[indexed.end():].strip(" ：:—-")
            if not line or raw.lstrip().startswith("#") and not re.search(CLOCK, line):
                continue
            timed = re.match(rf"^{CLOCK}\s*(?:[-–—至]\s*{CLOCK})?\s*[：:—-]?\s*(.+)$", line)
            label = timed[timed.lastindex] if timed else line
            if not (timed or day and (dated or indexed or raw.lstrip().startswith(("-", "*", "+")))):
                if line != title and not raw.lstrip().startswith("#"):
                    prose.append(line)
                continue
            entry = _activity(day, timed[0] if timed else "", label)
        if entry:
            activities.append(entry)
        elif label:
            unplaced.append(label)

    activities = list(dict.fromkeys(activities))
    if len(activities) > MAX_ACTIVITIES:
        raise ValueError("单次最多导入 200 项安排，请分批导入。")
    days = [date.fromisoformat(item[0]) for item in activities]
    if days or date_candidates:
        start = start or min(days or date_candidates)
        end = end or max(days or date_candidates)
    if start and not end:
        end = start

    user_notes = next((fields[k] for k in ("行程备注", "备注", "摘要") if k in fields), "")
    highlights = list(dict.fromkeys(item[2] for item in activities))
    summary = []
    if start and end and start <= end:
        summary.append(f"行程共 {(end - start).days + 1} 天，已整理 {len(activities)} 项安排。")
    elif activities:
        summary.append(f"已整理 {len(activities)} 项安排。")
    if highlights:
        summary.append("主要安排：" + "、".join(highlights[:5]) + ("等。" if len(highlights) > 5 else "。"))
    if user_notes:
        summary.append(user_notes)
    if prose:
        sentences = [sentence.strip() for sentence in re.split(r"(?<=[。！？；])|\n", "\n".join(prose))
                     if sentence.strip()]
        if sentences:
            summary.append("原文要点：" + " ".join(sentences[:3])[:400])
    if unplaced:
        summary.append("日期待确认：" + "、".join(unplaced) + "。")
    if not (title or destination or activities or start or user_notes or unplaced):
        raise ValueError("未找到可识别的行程。可加上「目的地：…」、日期或带日期的安排。")

    return {
        "title": title[:100],
        "destination": destination[:120],
        "start": start,
        "end": end,
        "notes": "\n".join(summary),
        "activities": activities,
        "unplaced": len(unplaced),
    }
