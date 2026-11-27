import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from geography import cc


# GeoNames province codes used in saved travel records, mapped to map adcodes.
PROVINCES = {
    "01": "340000", "02": "330000", "03": "360000", "04": "320000",
    "05": "220000", "06": "630000", "07": "350000", "08": "230000",
    "09": "410000", "10": "130000", "11": "430000", "12": "420000",
    "13": "650000", "14": "540000", "15": "620000", "16": "450000",
    "18": "520000", "19": "210000", "20": "150000", "21": "640000",
    "22": "110000", "23": "310000", "24": "140000", "25": "370000",
    "26": "610000", "28": "120000", "29": "530000", "30": "440000",
    "31": "460000", "32": "510000", "33": "500000", "TW": "710000",
    "HK": "810000", "MO": "820000",
}
CITY_REGIONS = {"110000", "120000", "310000", "500000", "810000", "820000"}
CHINA_LABELS = {"中国", "china", "cn", "中华人民共和国"}
SUFFIX = re.compile(r"(特别行政区|自治州|地区|盟|市|县|区)$")


def _normalize(name):
    return cc.convert(name.split("（")[0].split(" (")[0].strip()).casefold()


def _aliases(name):
    name = _normalize(name)
    return {name, SUFFIX.sub("", name)}


# Nationwide and provincial outlines: DataV.GeoAtlas.
# Taiwan county/city outlines: NLSC open data via geo.maderaojen.me.
@lru_cache(maxsize=1)
def _china_map():
    return json.loads(Path(__file__).with_name("china_map.json").read_text(encoding="utf-8"))


def summarize_china_visits(rows, provinces):
    counts = Counter()
    unmatched = 0
    by_code = {province["code"]: province for province in provinces}
    for country, region_code, location, city_name, count in rows:
        code = region_code or ""
        if not code.startswith("CN.") and _normalize(country) not in CHINA_LABELS:
            continue

        province_code = PROVINCES.get(code[3:]) if code.startswith("CN.") else None
        if province_code is None:
            province_code = next(
                (p["code"] for p in provinces if _normalize(p["name"]) == _normalize(location)),
                None,
            )
        selected = [by_code[province_code]] if province_code in by_code else provinces
        city = city_name.strip() or (location if not code else "")
        if not city and province_code in CITY_REGIONS:
            counts[province_code] += count
            continue

        matches = []
        if city:
            target = _normalize(city)
            for province in selected:
                if province["code"] in CITY_REGIONS and target in _aliases(province["name"]):
                    matches.append((province["code"], target == _normalize(province["name"])))
                matches.extend(
                    (area["code"], target == _normalize(area["name"]))
                    for area in province["cities"]
                    if target in _aliases(area["name"])
                )
        exact = [candidate for candidate, is_exact in matches if is_exact]
        candidates = exact or [candidate for candidate, _ in matches]
        if len(candidates) == 1:
            counts[candidates[0]] += count
        else:
            unmatched += count
    return counts, unmatched


def china_payload(rows):
    boundaries = _china_map()
    counts, unmatched = summarize_china_visits(rows, boundaries["provinces"])
    return {"boundaries": boundaries, "counts": counts, "unmatched": unmatched}
