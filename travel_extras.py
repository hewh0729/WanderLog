from collections import Counter
from datetime import date
from decimal import Decimal

import streamlit as st

from database import (
    delete_expense,
    delete_favorite,
    get_expense_trip_options,
    get_expenses,
    get_favorites,
    save_expense,
    save_favorite,
)

CATEGORIES = ("交通", "住宿", "餐饮", "门票", "购物", "其他")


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
    heading, action = st.columns([3, 2], vertical_alignment="center")
    heading.title("目的地收藏")
    if action.button("＋ 添加收藏", type="primary"):
        edit_favorite()

    favorites = get_favorites(_user_id())
    if not favorites:
        st.info("还没有收藏。可以先添加一个想去的地方。")
        return

    query = st.text_input("搜索收藏", placeholder="输入目的地名称或城市").strip().casefold()
    matches = [
        entry for entry in favorites
        if any(query in entry[field].casefold() for field in ("name", "location", "notes"))
    ]
    if not matches:
        st.info("没有找到匹配的收藏。")

    for entry in matches:
        with st.container(border=True):
            details, edit, remove = st.columns([4, 1, 1], vertical_alignment="center")
            details.text(entry["name"])
            if entry["location"]:
                details.caption(entry["location"])
            if entry["notes"]:
                details.text(entry["notes"])
            if edit.button("编辑", key=f"edit_favorite_{entry['id']}"):
                edit_favorite(entry)
            if remove.button("移除", key=f"remove_favorite_{entry['id']}"):
                confirm_remove(entry["name"], entry["id"], delete_favorite)


@st.dialog("消费记录", width="large")
def edit_expense(expense=None):
    saved = dict(expense) if expense is not None else {}
    trips = {trip["id"]: trip for trip in get_expense_trip_options(_user_id())}
    trip_ids = [None, *trips]
    current_trip = saved.get("trip_id")
    with st.form("expense_form"):
        title = st.text_input("消费项目", value=saved.get("title", ""), max_chars=100)
        left, right = st.columns(2)
        category = left.selectbox("分类", CATEGORIES, index=CATEGORIES.index(saved.get("category", "其他")))
        amount = right.number_input(
            "金额（人民币）", min_value=0.0, max_value=999999.99,
            value=saved.get("amount_cents", 0) / 100, step=0.01, format="%.2f",
        )
        left, right = st.columns(2)
        spent_on = left.date_input(
            "消费日期", date.fromisoformat(saved["spent_on"]) if saved else date.today(),
            min_value=date(1900, 1, 1), max_value=date(2100, 12, 31),
        )
        trip_id = right.selectbox(
            "关联旅行（选填）", trip_ids,
            index=trip_ids.index(current_trip) if current_trip in trip_ids else 0,
            format_func=lambda key: f"{trips[key]['title']} · {trips[key]['start_date']}" if key is not None else "不关联",
        )
        notes = st.text_area("备注（选填）", value=saved.get("notes", ""))
        submitted = st.form_submit_button("保存消费", type="primary")

    if submitted:
        if not title.strip():
            st.error("请填写消费项目。")
            return
        cents = Decimal(str(amount)) * 100
        if cents != cents.to_integral_value():
            st.error("金额最多保留两位小数。")
            return
        try:
            save_expense(
                _user_id(), title.strip(), category, int(cents), spent_on, trip_id, notes.strip(),
                saved.get("id"),
            )
        except ValueError as error:
            st.error(str(error))
            return
        st.rerun()


def show_expenses():
    heading, action = st.columns([3, 2], vertical_alignment="center")
    heading.title("消费统计")
    if action.button("＋ 记一笔", type="primary"):
        edit_expense()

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
    st.dataframe(
        [{"分类": label, "金额": format_yuan(cents)} for label, cents in totals.most_common()],
        hide_index=True, width="stretch",
    )
    st.subheader("消费明细")
    for entry in matches:
        with st.container(border=True):
            details, price, edit, remove = st.columns([4, 2, 1, 1], vertical_alignment="center")
            details.text(entry["title"])
            details.caption(" · ".join(filter(None, (entry["spent_on"], entry["category"], entry["trip_title"]))))
            if entry["notes"]:
                details.text(entry["notes"])
            price.text(format_yuan(entry["amount_cents"]))
            if edit.button("编辑", key=f"edit_expense_{entry['id']}"):
                edit_expense(entry)
            if remove.button("移除", key=f"remove_expense_{entry['id']}"):
                confirm_remove(entry["title"], entry["id"], delete_expense)
