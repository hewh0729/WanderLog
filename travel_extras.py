from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from random import sample
import re
import unicodedata

import streamlit as st

from database import (
    delete_expense,
    delete_favorite,
    get_expense_trip_options,
    get_expenses,
    get_favorites,
    get_trip_location_counts,
    save_expense,
    save_expenses,
    save_favorite,
)

from exchange_rates import CURRENCIES, compact_conversion_notes, conversion_note, convert_to_yuan, exchange_rate, rate_source
from expense_import import CATEGORIES, MAX_TEXT, amount_to_cents, parse_expense_text
from geography import EN, ZH, cc, get_countries
from receipt_ocr import recognize_receipt



EXPENSE_ICONS = {
    "交通": "train",
    "住宿": "hotel",
    "餐饮": "restaurant",
    "门票": "confirmation_number",
    "购物": "shopping_bag",
    "其他": "receipt_long",
}

CITY_IMAGES = Path(__file__).with_name("city_assets")
RECOMMENDED_CITIES = (
    ("kyoto", "京都", "JP", "日本", "从东山石板路走到八坂塔，沿着鸭川散步，留出半天逛寺院和庭园。", ("Kyoto", "Kyōto")),
    ("chengdu", "成都", "CN", "中国 · 四川", "去老街吃小吃，在人民公园喝盖碗茶，再留一个早晨看大熊猫。", ("Chengdu",)),
    ("lisbon", "里斯本", "PT", "葡萄牙", "沿阿尔法玛的坡道看黄色电车，到观景台俯瞰红屋顶和特茹河。", ("Lisbon", "Lisboa")),
    ("singapore", "新加坡", "SG", "新加坡", "白天逛街区和小贩中心，傍晚去滨海湾，在超级树下看天色变暗。", ("Singapore",)),
    ("hangzhou", "杭州", "CN", "中国 · 浙江", "沿西湖走一段苏堤，再到湖边找个安静的地方喝茶。", ("Hangzhou", "Hangchow")),
    ("guangzhou", "广州", "CN", "中国 · 广东", "从老城区的骑楼走到珠江边，留一顿饭试试广式点心。", ("Guangzhou", "Canton")),
    ("osaka", "大阪", "JP", "日本", "白天逛大阪城公园，晚上沿道顿堀散步，顺路尝尝章鱼烧。", ("Osaka", "Ōsaka")),
    ("porto", "波尔图", "PT", "葡萄牙", "沿杜罗河走过彩色河岸街屋，在路易一世大桥上看看两岸风景。", ("Porto", "Oporto")),
)


def _location_parts(value):
    text = cc.convert(unicodedata.normalize("NFKC", value)).casefold()
    return {
        part.strip().removesuffix("市")
        for part in re.split(r"[()·、,，/／、;；]", text)
        if part.strip()
    }


def _recommended_cities(rows):
    countries = get_countries()
    for city in RECOMMENDED_CITIES:
        _, name, country_code, _, _, aliases = city
        country_names = {country_code.casefold()}
        for label in (countries[country_code], ZH.territories.get(country_code), EN.territories.get(country_code)):
            if label:
                country_names.update(_location_parts(label))

        city_names = _location_parts(name)
        for alias in aliases:
            city_names.update(_location_parts(alias))

        for country, region, saved_location, city_name, _ in rows:
            region_country = region.split(".", 1)[0] if region else None
            if region_country != country_code and (region_country or not (_location_parts(country) & country_names)):
                continue
            recorded_city = city_name.strip() or (saved_location if not region else "")
            if country_code == "SG" or _location_parts(recorded_city) & city_names:
                break
        else:
            yield city


def _show_city_recommendations(user_id, favorites):
    candidates = {city[0]: city for city in _recommended_cities(get_trip_location_counts(user_id))}
    batch_size = 4
    can_refresh = len(candidates) > batch_size
    with st.container(key="city_recommendation_heading"):
        heading, action = st.columns([3, 2], vertical_alignment="center")
        heading.html('<h2 class="favorites-heading">推荐城市</h2>')
        refresh = action.button(
            "换一批", type="primary", width=112,
            key="refresh_city_recommendations",
            disabled=not can_refresh,
            help=None if can_refresh else "当前未到访的候选城市已全部显示。",
        )
    if not candidates:
        st.info("这组推荐城市都已有到访记录。")
        return

    batch_key = f"recommended_city_batch_{user_id}"
    current = [key for key in st.session_state.get(batch_key, ()) if key in candidates]
    alternatives = [key for key in candidates if key not in current]
    if refresh:
        next_batch = sample(alternatives, min(batch_size, len(alternatives)))
        current = next_batch + sample(current, min(batch_size - len(next_batch), len(current)))
    else:
        current += alternatives[:batch_size - len(current)]
    st.session_state[batch_key] = current
    cities = [candidates[key] for key in current]

    saved_names = set()
    for entry in favorites:
        saved_names.update(_location_parts(entry["name"]))

    with st.container(key="recommended_cities"):
        for offset in range(0, len(cities), 2):
            row = cities[offset:offset + 2]
            columns = st.columns(2, border=len(row) == 2)
            for column, city in zip(columns, row):
                key, name, _, location, description, aliases = city
                already_saved = any(_location_parts(alias) & saved_names for alias in (name, *aliases))
                card = column if len(row) == 2 else column.container(border=True)
                with card:
                    st.image(str(CITY_IMAGES / f"{key}.jpg"), width="stretch")
                    st.subheader(name)
                    st.caption(location)
                    st.write(description)
                    if st.button("已收藏" if already_saved else "收藏",
                                 disabled=already_saved, key=f"favorite_city_{key}"):
                        save_favorite(user_id, name, location, "")
                        st.rerun()


def format_yuan(cents):
    whole, fraction = divmod(cents, 100)
    return f"¥{whole:,}.{fraction:02d}"


def _user_id():
    return st.session_state.user["id"]


@st.dialog("收藏目的地")
def edit_favorite(favorite=None):
    saved = dict(favorite) if favorite is not None else {}
    with st.form("favorite_form"):
        name = st.text_input("目的地名称", value=saved.get("name", ""), max_chars=100)
        location = st.text_input("所在城市或地区（选填）", value=saved.get("location", ""), max_chars=100)
        notes = st.text_area("备注（选填）", value=saved.get("notes", ""))
        submitted = st.form_submit_button("保存收藏", type="primary")
    if submitted:
        if not name.strip():
            st.error("请填写目的地名称。")
            return
        try:
            save_favorite(_user_id(), name.strip(), location.strip(), notes.strip(), saved.get("id"))
        except ValueError as error:
            st.error(str(error))
            return
        st.rerun()


@st.dialog("确认移除")
def confirm_remove(label, entry_id, delete_entry):
    st.write(f"移除「{label}」？")
    if st.button("确认移除", type="primary"):
        if not delete_entry(_user_id(), entry_id):
            st.error("这条记录已不存在。")
            return
        st.rerun()


def show_favorites():
    st.html("""
        <style>
        .st-key-recommended_cities [data-testid="stImage"] img,
        .st-key-saved_cities [data-testid="stImage"] img {
            width: 100%;
            height: auto;
            aspect-ratio: 16 / 9;
            object-fit: cover;
        }
        .st-key-saved_cities .favorite-placeholder {
            display: grid;
            place-items: center;
            aspect-ratio: 16 / 9;
            border-radius: 8px;
            background: #E8EEE8;
            color: #39765B;
            font-size: 1.5rem;
        }
        .st-key-favorites_heading .favorites-heading,
        .st-key-city_recommendation_heading .favorites-heading {
            margin: 0;
            padding: 0;
            line-height: 1.2;
            text-align: left;
        }
        .st-key-favorites_heading [data-testid="stElementContainer"]:has([data-testid="stButton"]),
        .st-key-city_recommendation_heading [data-testid="stElementContainer"]:has([data-testid="stButton"]) {
            align-self: flex-end;
        }
        .st-key-favorites_heading button,
        .st-key-city_recommendation_heading button {
            min-height: 42px;
        }
        </style>
    """)
    with st.container(key="favorites_heading"):
        heading, action = st.columns([3, 2], vertical_alignment="center")
        heading.html('<h1 class="favorites-heading">目的地收藏</h1>')
        if action.button("＋ 添加收藏", type="primary", width=112):
            edit_favorite()

    user_id = _user_id()
    favorites = get_favorites(user_id)
    if not favorites:
        st.info("还没有收藏。可以先添加一个想去的地方。")
    else:
        query = st.text_input("搜索收藏", placeholder="输入目的地名称或城市").strip().casefold()
        matches = [
            entry for entry in favorites
            if any(query in entry[field].casefold() for field in ("name", "location", "notes"))
        ]
        if not matches:
            st.info("没有找到匹配的收藏。")

        city_images = {
            alias: CITY_IMAGES / f"{city[0]}.jpg"
            for city in RECOMMENDED_CITIES
            for name in (city[1], *city[5])
            for alias in _location_parts(name)
        }
        with st.container(key="saved_cities"):
            for entry in matches:
                image = next((city_images[name] for name in _location_parts(entry["name"])
                              if name in city_images), None)
                with st.container(border=True):
                    thumbnail, details, actions = st.columns([2, 4, 2], vertical_alignment="center")
                    if image:
                        thumbnail.image(str(image), width="stretch")
                    else:
                        thumbnail.html('<div class="favorite-placeholder" aria-hidden="true">♡</div>')
                    details.subheader(entry["name"])
                    if entry["location"] and entry["location"].strip() != entry["name"].strip():
                        details.caption(entry["location"])
                    if entry["notes"]:
                        details.text(entry["notes"])
                    with actions.container(horizontal=True, horizontal_alignment="right"):
                        if st.button("编辑", key=f"edit_favorite_{entry['id']}"):
                            edit_favorite(entry)
                        if st.button("移除", key=f"remove_favorite_{entry['id']}"):
                            confirm_remove(entry["name"], entry["id"], delete_favorite)

    _show_city_recommendations(user_id, favorites)


def _receipt_amount_picker(expense_key, amount_key, title_key):
    with st.expander("从票据图片识别消费项目和金额"):
        receipt = st.file_uploader(
            "上传票据或付款截图", type=["jpg", "jpeg", "png", "webp"],
            max_upload_size=10, key=f"{expense_key}_receipt",
            help="识别在本机进行，图片不会随消费记录保存。",
        )
        result_key = f"{expense_key}_ocr_result"
        file_id = receipt.file_id if receipt else None
        if st.button("识别金额", disabled=receipt is None, key=f"{expense_key}_scan"):
            previous = st.session_state.pop(result_key, None)
            try:
                with st.spinner("正在读取消费金额…"):
                    candidates, foreign, title = recognize_receipt(receipt)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state[result_key] = (file_id, candidates, foreign, title)
                current_title = st.session_state.get(title_key, "").strip()
                if title and (not current_title or previous and current_title == previous[3]):
                    st.session_state[title_key] = title
                if foreign:
                    st.session_state.pop(f"{expense_key}_exchange_result", None)
                    st.session_state[amount_key] = 0.0
                    st.toast("检测到外币，可使用汇率换算或手动填写人民币金额。", icon="⚠️")

        result = st.session_state.get(result_key)
        if not result or receipt is None or result[0] != file_id:
            return
        _, candidates, foreign, title = result
        if foreign:
            st.warning("检测到外币。美元、日元、欧元、港币和新台币可在下方按消费日期换算。")
        if title:
            st.caption(f"识别到的消费项目：{title}")
        if not candidates:
            st.info("没识别到可用金额。可以换一张图片，或在下方手动填写。")
            return

        options = dict(candidates)
        choice = st.selectbox(
            "识别到的金额", list(options),
            format_func=lambda cents: f"{cents / 100:,.2f} · {options[cents]}",
            key=f"{expense_key}_amount_choice_{file_id}",
        )
        if st.button("填入人民币金额", disabled=foreign, key=f"{expense_key}_apply_amount"):
            st.session_state.pop(f"{expense_key}_exchange_result", None)
            st.session_state[amount_key] = choice / 100
            st.caption("已填入金额，请核对后保存。")


def _currency_converter(expense_key, amount_key, spent_on):
    result_key = f"{expense_key}_exchange_result"
    with st.expander("按消费日期换算外币"):
        left, right = st.columns(2)
        currency = left.selectbox(
            "原币种", list(CURRENCIES), format_func=lambda code: f"{CURRENCIES[code]}（{code}）",
            key=f"{expense_key}_currency",
        )
        original = right.text_input(
            "原币金额", placeholder="例如 1280", max_chars=24, key=f"{expense_key}_original"
        ).strip()
        if st.button("获取汇率并填入人民币", disabled=not original, key=f"{expense_key}_convert"):
            st.session_state.pop(result_key, None)
            try:
                with st.spinner("正在获取消费日期的参考汇率…"):
                    quoted, rate = exchange_rate(currency, spent_on)
                yuan = convert_to_yuan(original, rate)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state[amount_key] = float(yuan)
                st.session_state[result_key] = (spent_on, currency, original, quoted, rate, yuan)

        result = st.session_state.get(result_key)
        if result and result[:3] == (spent_on, currency, original):
            _, _, _, quoted, rate, yuan = result
            st.success(f"已填入 ¥{yuan:,.2f}。")
            st.caption(f"报价日 {quoted.isoformat()} · 1 {currency} = {rate:f} CNY · {rate_source(currency)}")
            return result
        if result:
            if st.session_state.get(amount_key) == float(result[-1]):
                st.session_state[amount_key] = 0.0
            st.session_state.pop(result_key, None)
            st.info("日期、币种或原币金额已更改，请重新获取汇率。")
    return None


@st.dialog("消费记录", width="large")
def edit_expense(expense=None):
    saved = dict(expense) if expense is not None else {}
    trips = {trip["id"]: trip for trip in get_expense_trip_options(_user_id())}
    trip_ids = [None, *trips]
    current_trip = saved.get("trip_id")
    expense_key = f"expense_{_user_id()}_{saved.get('id', 'new')}"
    amount_key = f"{expense_key}_amount"
    title_key = f"{expense_key}_title"
    _receipt_amount_picker(expense_key, amount_key, title_key)
    if title_key not in st.session_state:
        st.session_state[title_key] = saved.get("title", "")
    if amount_key not in st.session_state:
        st.session_state[amount_key] = saved.get("amount_cents", 0) / 100
    spent_on = st.date_input(
        "消费日期", date.fromisoformat(saved["spent_on"]) if saved else date.today(),
        min_value=date(1900, 1, 1), max_value=date(2100, 12, 31),
        key=f"{expense_key}_date",
    )
    conversion = _currency_converter(expense_key, amount_key, spent_on)
    with st.form("expense_form"):
        title = st.text_input("消费项目", max_chars=100, key=title_key)
        left, right = st.columns(2)
        category = left.selectbox("分类", CATEGORIES, index=CATEGORIES.index(saved.get("category", "其他")))
        amount = right.number_input(
            "金额（人民币）", min_value=0.0, max_value=999999.99,
            step=0.01, format="%.2f", key=amount_key,
        )
        trip_id = st.selectbox(
            "关联旅行（选填）", trip_ids,
            index=trip_ids.index(current_trip) if current_trip in trip_ids else 0,
            format_func=lambda key: f"{trips[key]['title']} · {trips[key]['start_date']}" if key is not None else "不关联",
        )
        notes = st.text_area("备注（选填）", value=compact_conversion_notes(saved.get("notes", "")))
        submitted = st.form_submit_button("保存消费", type="primary")

    if submitted:
        if not title.strip():
            st.error("请填写消费项目。")
            return
        try:
            cents = amount_to_cents(amount)
            stored_notes = notes.strip()
            if conversion and amount_to_cents(conversion[-1]) == cents:
                _, currency, original, quoted, rate, _ = conversion
                note = compact_conversion_notes(conversion_note(currency, original, quoted, rate))
                if note not in stored_notes:
                    stored_notes = "\n".join(filter(None, (stored_notes, note)))
            save_expense(_user_id(), title.strip(), category, cents, spent_on, trip_id, stored_notes, saved.get("id"))
        except ValueError as error:
            st.error(str(error))
            return
        st.session_state.pop(f"{expense_key}_ocr_result", None)
        st.session_state.pop(f"{expense_key}_exchange_result", None)
        st.rerun()


def _save_imported_expenses(rows, trip_id):
    entries = []
    for index, row in enumerate(rows, start=1):
        if not row["导入"]:
            continue
        try:
            title = (row["项目"] or "").strip()
            if not 1 <= len(title) <= 100:
                raise ValueError("项目名称应为 1 至 100 个字符。")
            try:
                spent_on = date.fromisoformat(str(row["日期"] or ""))
            except ValueError as error:
                raise ValueError("请按 YYYY-MM-DD 填写日期。") from error
            if not 1900 <= spent_on.year <= 2100:
                raise ValueError("消费日期须在 1900 至 2100 年之间。")
            if row["分类"] not in CATEGORIES:
                raise ValueError("请从列表选择分类。")
            if row["外币原文"] and not row["人民币金额"]:
                raise ValueError("请手动填写换算后的人民币金额，或取消勾选该笔。")
            cents = amount_to_cents(row["人民币金额"])
            same_conversion = row["换算金额"] and cents == amount_to_cents(row["换算金额"])
            if same_conversion and row["换算消费日期"] != spent_on.isoformat():
                raise ValueError("消费日期已修改，请重新换算，或手动修改人民币金额。")
            note = compact_conversion_notes(row["汇率说明"]) if same_conversion else ""
        except ValueError as error:
            raise ValueError(f"第 {index} 行：{error}") from error
        entries.append((title, row["分类"], cents, spent_on, "\n".join(filter(None, (row["备注"], note)))))

    if not entries:
        raise ValueError("请至少勾选一笔消费。")
    save_expenses(_user_id(), entries, trip_id)
    return len(entries)


def _convert_import_rows(rows):
    pending = []
    failures = set()
    for row in rows:
        needs_conversion = not row["人民币金额"] or (
            row["人民币金额"] == row["换算金额"] and row["日期"] != row["换算消费日期"]
        )
        if row["导入"] and row["原币种"] and needs_conversion:
            try:
                day = date.fromisoformat(row["日期"])
            except (TypeError, ValueError):
                failures.add("有记录的日期无效，请修正后重试。")
            else:
                pending.append((row, (row["原币种"], day)))

    def lookup(key):
        try:
            return exchange_rate(*key)
        except ValueError as error:
            return str(error)

    keys = list(dict.fromkeys(key for _, key in pending))
    with ThreadPoolExecutor(max_workers=6) as executor:
        quotes = dict(zip(keys, executor.map(lookup, keys)))

    converted = 0
    for row, key in pending:
        quote = quotes[key]
        if isinstance(quote, str):
            failures.add(quote)
            continue
        quoted, rate = quote
        currency = key[0]
        try:
            yuan = convert_to_yuan(row["原币金额"], rate)
        except ValueError as error:
            failures.add(str(error))
            continue
        row["人民币金额"] = f"{yuan:.2f}"
        row["换算金额"] = row["人民币金额"]
        row["换算消费日期"] = key[1].isoformat()
        row["汇率说明"] = conversion_note(currency, row["原币金额"], quoted, rate)
        converted += 1
    return converted, sorted(failures)


@st.dialog("从文字导入消费", width="large")
def import_expenses():
    text = st.text_area(
        "粘贴消费清单",
        placeholder="例如：2026-11-28 高铁票 129.50 元；午餐 56.80 元",
        max_chars=MAX_TEXT, height=160, key="expense_import_text",
    )
    fallback = st.date_input(
        "原文未写日期时使用", value=date.today(),
        min_value=date(1900, 1, 1), max_value=date(2100, 12, 31),
        key="expense_import_fallback_date",
    )
    key = f"expense_import_preview_{_user_id()}"
    if st.button("识别并预览", key="expense_import_parse"):
        previous = st.session_state.pop(key, {})
        try:
            rows, skipped = parse_expense_text(text, fallback)
            if not rows:
                raise ValueError("没有识别到消费项目和金额，请检查粘贴的内容。")
        except ValueError as error:
            st.error(str(error))
            return
        st.session_state[key] = {
            "rows": [{"导入": True, **row} for row in rows],
            "skipped": skipped,
            "revision": previous.get("revision", 0) + 1,
        }

    draft = st.session_state.get(key)
    if not draft:
        return

    st.caption(f"识别到 {len(draft['rows'])} 笔。可直接修改表格，取消勾选的行不会保存。")
    if any(row["外币原文"] for row in draft["rows"]):
        st.warning("外币金额请按日期换算后核对。无法识别币种或没有报价的记录可手动填写。")
    if draft["skipped"]:
        with st.expander(f"查看 {len(draft['skipped'])} 段未识别的文字"):
            st.text("\n".join(draft["skipped"]))

    trips = {trip["id"]: trip for trip in get_expense_trip_options(_user_id())}
    trip_id = st.selectbox(
        "这批消费关联的旅行（选填）", [None, *trips],
        format_func=lambda value: f"{trips[value]['title']} · {trips[value]['start_date']}" if value is not None else "不关联",
        key="expense_import_trip",
    )
    editor_key = f"{key}_table_{draft['revision']}"
    if any(row["原币种"] for row in draft["rows"]) and st.button("按日期换算外币", key="expense_import_exchange"):
        rows = [dict(row) for row in draft["rows"]]
        for index, updates in st.session_state.get(editor_key, {}).get("edited_rows", {}).items():
            rows[int(index)].update(updates)
        with st.spinner("正在查询对应消费日期的汇率…"):
            count, failures = _convert_import_rows(rows)
        draft = {**draft, "rows": rows, "revision": draft["revision"] + 1}
        st.session_state[key] = draft
        editor_key = f"{key}_table_{draft['revision']}"
        st.info(f"已换算 {count} 笔，请核对表格中的人民币金额和报价日。")
        for failure in failures:
            st.warning(failure)
    rows = st.data_editor(
        draft["rows"], key=editor_key,
        hide_index=True, width="stretch", disabled=["外币原文", "原币种", "原币金额", "换算消费日期", "换算金额", "汇率说明"],
        column_config={
            "分类": st.column_config.SelectboxColumn(options=CATEGORIES),
            "人民币金额": st.column_config.TextColumn(help="填写数字，最多两位小数。"),
            "外币原文": st.column_config.TextColumn(width="medium"),
            "原币种": None,
            "原币金额": None,
            "换算消费日期": None,
            "换算金额": None,
            "汇率说明": st.column_config.TextColumn(width="large"),
        },
    )
    if st.button("保存选中的消费", type="primary", key="expense_import_save"):
        try:
            count = _save_imported_expenses(rows, trip_id)
        except ValueError as error:
            st.error(str(error))
            return
        st.session_state.pop(key, None)
        st.session_state.expense_import_saved = count
        st.rerun()


def show_expenses():
    heading, actions = st.columns([3, 2], vertical_alignment="center")
    heading.title("消费统计")
    with actions.container(horizontal=True, horizontal_alignment="right"):
        if st.button("导入文字"):
            st.session_state.pop(f"expense_import_preview_{_user_id()}", None)
            import_expenses()
        if st.button("＋ 记一笔", type="primary"):
            edit_expense()

    st.caption("支持票据识别、文字导入，并按消费日期换算美元、日元、欧元、港币和新台币。")
    if count := st.session_state.pop("expense_import_saved", 0):
        st.success(f"已导入 {count} 笔消费。")
    expenses = get_expenses(_user_id())
    if not expenses:
        st.info("还没有消费记录。点击「记一笔」添加第一项开支。")
        return

    months = sorted({expense["spent_on"][:7] for expense in expenses}, reverse=True)
    trip_options = {
        expense["trip_id"]: expense["trip_title"]
        for expense in expenses if expense["trip_title"] is not None
    }
    left, center, right = st.columns(3)
    month = left.selectbox("月份", ["全部月份", *months])
    category = center.selectbox("消费分类", ["全部分类", *CATEGORIES])
    trip_id = right.selectbox(
        "旅行记录", [None, *trip_options],
        format_func=lambda key: trip_options[key] if key is not None else "全部旅行",
    )
    matches = [
        expense for expense in expenses
        if (month == "全部月份" or expense["spent_on"].startswith(month))
        and (category == "全部分类" or expense["category"] == category)
        and (trip_id is None or expense["trip_id"] == trip_id)
    ]
    totals = Counter()
    for expense in matches:
        totals[expense["category"]] += expense["amount_cents"]
    left, right = st.columns(2)
    left.metric("筛选后合计", format_yuan(sum(totals.values())))
    right.metric("消费笔数", len(matches))

    if not matches:
        st.info("当前筛选条件下没有消费记录。")
        return

    st.subheader("分类小计")
    st.table(
        [
            {"分类": f":material/{EXPENSE_ICONS.get(label, EXPENSE_ICONS['其他'])}: {label}",
             "金额": format_yuan(cents)}
            for label, cents in totals.most_common()
        ],
        hide_index=True, width="stretch",
    )
    st.subheader("消费明细")
    st.html("""
        <style>
        [class*="st-key-expense_icon_"] [data-testid="stMarkdownContainer"] p {
            display: grid;
            place-items: center;
            width: 2.25rem;
            height: 2.25rem;
            margin: 0;
            border-radius: 0.65rem;
            background: #E8EEE8;
            color: #285443;
        }
        </style>
    """)
    for entry in matches:
        with st.container(border=True):
            icon, details, price, edit, remove = st.columns(
                [0.85, 4, 2, 1, 1], vertical_alignment="center"
            )
            symbol = EXPENSE_ICONS.get(entry["category"], EXPENSE_ICONS["其他"])
            with icon.container(key=f"expense_icon_{entry['id']}"):
                st.markdown(f":material/{symbol}:")
            details.text(entry["title"])
            details.caption(" · ".join(filter(None, (entry["spent_on"], entry["category"], entry["trip_title"]))))
            notes = compact_conversion_notes(entry["notes"])
            if notes:
                details.text(notes)
            price.text(format_yuan(entry["amount_cents"]))
            if edit.button("编辑", key=f"edit_expense_{entry['id']}"):
                edit_expense(entry)
            if remove.button("移除", key=f"remove_expense_{entry['id']}"):
                confirm_remove(entry["title"], entry["id"], delete_expense)
