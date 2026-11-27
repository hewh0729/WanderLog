import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

import streamlit as st

from china_footprints import china_payload
from database import get_trip_country_counts, get_trip_location_counts
from geography import EN, ZH, get_countries


# Natural Earth public-domain 1:50m Admin 0 Countries, version 5.1.1.
# https://www.naturalearthdata.com/downloads/50m-cultural-vectors/
MAP_FILE = Path(__file__).with_name("world_map.json")

# Approximate label positions where the country layer has no separate polygon.
EXTRA_POINTS = {
    "BQ": (-68.27, 12.18), "BV": (3.36, -54.43), "CC": (96.83, -12.16),
    "CX": (105.63, -10.49), "GF": (-53.12, 3.93), "GI": (-5.35, 36.14),
    "GP": (-61.55, 16.25), "MQ": (-61.02, 14.65), "RE": (55.54, -21.13),
    "SJ": (16.25, 78.2), "TK": (-171.85, -9.18), "UM": (-177.38, 28.21),
    "YT": (45.17, -12.83),
}


def _country_aliases():
    aliases = {}
    for code, name in get_countries().items():
        for alias in (code, name, name.split("（")[0], EN.territories.get(code), ZH.territories.get(code)):
            if alias:
                aliases[alias.strip().casefold()] = code
    return aliases


def summarize_visits(rows):
    aliases = _country_aliases()
    visits = Counter()
    unmatched = Counter()
    for country, region_code, count in rows:
        code = region_code.split(".", 1)[0] if region_code else None
        code = code if code in get_countries() else aliases.get(country.strip().casefold())
        if code:
            visits[code] += count
        else:
            unmatched[country] += count
    return visits, unmatched


@lru_cache(maxsize=1)
def _map_features():
    return json.loads(MAP_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _globe_template():
    assets = Path(__file__).with_name("globe_assets")
    source = (assets / "globe.html").read_text(encoding="utf-8")
    d3 = (assets / "d3.min.js").read_text(encoding="utf-8")
    return source.replace("__D3__", d3)


def render_globe(visits, china):
    names = get_countries()
    countries = []
    for feature in _map_features():
        code = feature["code"]
        x, y = feature["point"]
        countries.append({
            "code": code,
            "name": names.get(code, feature["name"]).split("（")[0],
            "point": [x / 3 - 180, 85 - y / 3],
            "path": feature["path"],
            "count": visits.get(code, 0),
        })

    for code, point in EXTRA_POINTS.items():
        countries.append({
            "name": names.get(code, code).split("（")[0],
            "point": point,
            "count": visits.get(code, 0),
        })

    payload = json.dumps({"countries": countries, "china": china}, ensure_ascii=False).replace("<", "\\u003c")
    return _globe_template().replace("__GLOBE_DATA__", payload)


def show_footprints():
    st.title("旅行足迹")
    user_id = st.session_state.user["id"]
    visits, unmatched = summarize_visits(get_trip_country_counts(user_id))
    left, right = st.columns(2)
    left.metric("到访国家或地区", len(visits))
    right.metric("旅行记录", sum(visits.values()) + sum(unmatched.values()))

    st.iframe(render_globe(visits, china_payload(get_trip_location_counts(user_id))), height=545, alt="交互式世界旅行足迹地球")
    st.caption("灰色表示未到访，绿色越深表示到访次数越多。底图来自 Natural Earth。")

    if visits:
        countries = get_countries()
        st.dataframe(
            [{"国家或地区": countries[code], "旅行次数": count}
             for code, count in visits.most_common()],
            hide_index=True,
            width="stretch",
        )
    elif not unmatched:
        st.info("保存第一条旅行记录后，地图会点亮对应的国家或地区。")

    if unmatched:
        details = "、".join(f"{name}（{count} 次）" for name, count in unmatched.items())
        st.warning(f"以下记录的国家或地区暂时无法定位：{details}")
