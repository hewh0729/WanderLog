from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import geonamescache
from babel import Locale
from opencc import OpenCC
from pypinyin import lazy_pinyin


gc = geonamescache.GeonamesCache()
ZH = Locale.parse("zh_Hans")
EN = Locale.parse("en")
cc = OpenCC("t2s")

# GeoNames ADM1 data, CC BY 4.0.
# https://download.geonames.org/export/dump/admin1CodesASCII.txt
ADM1_FILE = Path(__file__).with_name("admin1CodesASCII.txt")
JAPAN_NAMES = {
    "01": "爱知县", "02": "秋田县", "03": "青森县", "04": "千叶县",
    "05": "爱媛县", "06": "福井县", "07": "福冈县", "08": "福岛县",
    "09": "岐阜县", "10": "群马县", "11": "广岛县", "12": "北海道",
    "13": "兵库县", "14": "茨城县", "15": "石川县", "16": "岩手县",
    "17": "香川县", "18": "鹿儿岛县", "19": "神奈川县", "20": "高知县",
    "21": "熊本县", "22": "京都府", "23": "三重县", "24": "宫城县",
    "25": "宫崎县", "26": "长野县", "27": "长崎县", "28": "奈良县",
    "29": "新潟县", "30": "大分县", "31": "冈山县", "32": "大阪府",
    "33": "佐贺县", "34": "埼玉县", "35": "滋贺县", "36": "岛根县",
    "37": "静冈县", "38": "栃木县", "39": "德岛县", "40": "东京都",
    "41": "鸟取县", "42": "富山县", "43": "和歌山县", "44": "山形县",
    "45": "山口县", "46": "山梨县", "47": "冲绳县",
}

CHINA_NAMES = {
    "01": "安徽省", "02": "浙江省", "03": "江西省", "04": "江苏省",
    "05": "吉林省", "06": "青海省", "07": "福建省", "08": "黑龙江省",
    "09": "河南省", "10": "河北省", "11": "湖南省", "12": "湖北省",
    "13": "新疆维吾尔自治区", "14": "西藏自治区", "15": "甘肃省",
    "16": "广西壮族自治区", "18": "贵州省", "19": "辽宁省",
    "20": "内蒙古自治区", "21": "宁夏回族自治区", "22": "北京市",
    "23": "上海市", "24": "山西省", "25": "山东省", "26": "陕西省",
    "28": "天津市", "29": "云南省", "30": "广东省", "31": "海南省",
    "32": "四川省", "33": "重庆市",
}
CHINA_ADDITIONAL_REGIONS = {
    "HK": ("香港特别行政区", "Hong Kong", 22.3193, 114.1694),
    "MO": ("澳门特别行政区", "Macao", 22.1987, 113.5439),
    "TW": ("台湾省", "Taiwan", 23.6978, 120.9605),
}


EXCLUDED_CODES = {
    "HK", "MO", "TW",
    "AN", "CS", "SU", "YU",
    "TP", "ZR", "DD", "FX"
}

COUNTRY_NAMES = {
    "CN": "中国",
    "GB": "英国",
    "US": "美国",
    "KR": "韩国",
    "KP": "朝鲜",
    "RU": "俄罗斯",
    "CZ": "捷克",
    "TR": "土耳其",
    "VN": "越南",
    "LA": "老挝",
    "MM": "缅甸",
    "BN": "文莱",
    "AE": "阿联酋"
}


def pinyin_key(text):

    return "".join(
        lazy_pinyin(text)
    ).casefold()


def bilingual_name(chinese, english):

    if not chinese or chinese == english:
        return english

    return f"{chinese}（{english}）"


# ==================== 国家旗帜 ====================

def get_flag(country_code):

    if country_code in EXCLUDED_CODES:
        return ""

    if (
        len(country_code) != 2
        or not country_code.isascii()
        or not country_code.isalpha()
    ):
        return ""

    return "".join(
        chr(127397 + ord(char))
        for char in country_code.upper()
    )


# ==================== 国家名称 ====================

@lru_cache(maxsize=1)
def get_countries():

    result = {}

    for code, info in gc.get_countries().items():

        if code in EXCLUDED_CODES:
            continue

        english = EN.territories.get(
            code, info["name"]
        )

        chinese = COUNTRY_NAMES.get(
            code,
            ZH.territories.get(code, english)
        )

        chinese = cc.convert(chinese)

        result[code] = bilingual_name(
            chinese, english
        )

    return dict(
        sorted(
            result.items(),
            key=lambda item: (
                item[0] != "CN",
                pinyin_key(item[1])
            )
        )
    )


def get_country_label(country_code):

    countries = get_countries()

    return (
        f"{get_flag(country_code)} "
        f"{countries[country_code]}"
    ).strip()


@lru_cache(maxsize=1)
def _admin1_rows():
    rows = defaultdict(list)
    with ADM1_FILE.open(encoding="utf-8") as source:
        for line in source:
            code, name, _, _ = line.rstrip("\n").split("\t")
            country, admin_code = code.split(".", 1)
            rows[country].append((admin_code, name))
    return rows


@lru_cache(maxsize=1)
def _representative_cities():
    representatives = {}
    for city in gc.get_cities().values():
        key = (city["countrycode"], city["admin1code"])
        current = representatives.get(key)
        if current is None or city["population"] > current["population"]:
            representatives[key] = city
    return representatives


@lru_cache(maxsize=256)
def get_subdivisions(country_code):
    if country_code not in get_countries():
        return ()

    rows = []
    for admin_code, name in _admin1_rows().get(country_code, ()):
        label = name
        if country_code == "CN":
            label = bilingual_name(CHINA_NAMES.get(admin_code), name)
        elif country_code == "JP":
            label = JAPAN_NAMES.get(admin_code, name)
        city = _representative_cities().get((country_code, admin_code), {})
        rows.append({
            "id": f"{country_code}.{admin_code}",
            "name": label,
            "latitude": city.get("latitude"),
            "longitude": city.get("longitude"),
        })

    if country_code == "CN":
        for code, (chinese, english, latitude, longitude) in CHINA_ADDITIONAL_REGIONS.items():
            rows.append({
                "id": f"CN.{code}",
                "name": bilingual_name(chinese, english),
                "latitude": latitude,
                "longitude": longitude,
            })

    if not rows:
        return ({
            "id": f"{country_code}.ALL",
            "name": "全国",
            "latitude": None,
            "longitude": None,
        },)

    rows.sort(key=lambda row: (pinyin_key(row["name"]), row["id"]))
    return tuple(rows)
