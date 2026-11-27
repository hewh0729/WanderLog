from datetime import date, time
from itertools import groupby

import streamlit as st

from itinerary_store import (
    delete_activity,
    delete_itinerary,
    get_itineraries,
    get_itinerary_activities,
    save_activity,
    save_itinerary,
)

MIN_DATE = date(1900, 1, 1)
MAX_DATE = date(2100, 12, 31)


def _user_id():
    return st.session_state.user["id"]


@st.dialog("行程信息", width="large")
def edit_itinerary(itinerary=None):
    existing = dict(itinerary) if itinerary is not None else {}
    today = date.today().isoformat()
    with st.form("itinerary_details"):
        title = st.text_input("行程名称", value=existing.get("title", ""), max_chars=100)
        destination = st.text_input("目的地", value=existing.get("destination", ""), max_chars=120)
        left, right = st.columns(2)
        start = left.date_input(
            "出发日期", date.fromisoformat(existing.get("start_date", today)),
            min_value=MIN_DATE, max_value=MAX_DATE,
        )
        end = right.date_input(
            "结束日期", date.fromisoformat(existing.get("end_date", today)),
            min_value=MIN_DATE, max_value=MAX_DATE,
        )
        notes = st.text_area("行程备注（选填）", value=existing.get("notes", ""))
        submitted = st.form_submit_button("保存行程", type="primary")

    if submitted:
        if not title.strip() or not destination.strip():
            st.error("请填写行程名称和目的地。")
            return
        try:
            itinerary_id = save_itinerary(
                _user_id(), title.strip(), destination.strip(), start, end, notes.strip(),
                itinerary_id=existing.get("id"),
            )
        except ValueError as error:
            st.error(str(error))
            return
        st.session_state.pending_itinerary = itinerary_id
        st.rerun()


@st.dialog("行程安排", width="large")
def edit_activity(itinerary, activity=None):
    existing = dict(activity) if activity is not None else {}
    start = date.fromisoformat(itinerary["start_date"])
    end = date.fromisoformat(itinerary["end_date"])
    with st.form("itinerary_activity"):
        title = st.text_input("安排名称", value=existing.get("title", ""), max_chars=100)
        left, right = st.columns(2)
        day = left.date_input(
            "日期", date.fromisoformat(existing.get("day", itinerary["start_date"])),
            min_value=start, max_value=end,
        )
        saved_time = existing.get("start_time")
        scheduled_time = right.time_input("时间（选填）", value=time.fromisoformat(saved_time) if saved_time else None)
        place = st.text_input("地点（选填）", value=existing.get("place", ""), max_chars=150)
        notes = st.text_area("备注（选填）", value=existing.get("notes", ""))
        submitted = st.form_submit_button("保存安排", type="primary")

    if submitted:
        if not title.strip():
            st.error("请填写安排名称。")
            return
        try:
            save_activity(
                _user_id(), itinerary["id"], day, scheduled_time, title.strip(), place.strip(), notes.strip(),
                activity_id=existing.get("id"),
            )
        except ValueError as error:
            st.error(str(error))
            return
        st.rerun()


@st.dialog("确认移除")
def confirm_removal(itinerary, activity=None):
    if activity is None:
        st.write(f"删除「{itinerary['title']}」及其全部安排？")
    else:
        st.write(f"移除「{activity['title']}」？")
    if st.button("确认移除", type="primary"):
        if activity is None:
            delete_itinerary(_user_id(), itinerary["id"])
        else:
            delete_activity(_user_id(), itinerary["id"], activity["id"])
        st.rerun()


def show_itineraries():
    heading, action = st.columns([3, 2], vertical_alignment="center")
    heading.title("行程规划")
    if action.button("＋ 新建行程", type="primary", width="content"):
        edit_itinerary()

    plans = {plan["id"]: plan for plan in get_itineraries(_user_id())}
    if not plans:
        st.info("还没有行程。点击「新建行程」添加目的地和旅行日期。")
        return

    requested = st.session_state.pop("pending_itinerary", None)
    active = requested if requested in plans else st.session_state.get("itinerary_selection")
    st.session_state.itinerary_selection = active if active in plans else next(iter(plans))
    active = st.selectbox(
        "选择行程", list(plans),
        format_func=lambda plan_id: f"{plans[plan_id]['title']} · {plans[plan_id]['start_date']}",
        key="itinerary_selection",
    )
    plan = plans[active]
    activities = get_itinerary_activities(_user_id(), active)

    with st.container(border=True):
        st.subheader(plan["title"])
        st.caption(f"{plan['destination']} · {plan['start_date']} 至 {plan['end_date']}")
        if plan["notes"]:
            st.text(plan["notes"])
        edit, remove, _ = st.columns([1, 1, 3])
        if edit.button("编辑行程", key=f"edit_itinerary_{active}"):
            edit_itinerary(plan)
        if remove.button("删除行程", key=f"delete_itinerary_{active}"):
            confirm_removal(plan)

    timeline, add = st.columns([3, 2], vertical_alignment="center")
    timeline.subheader("每日安排")
    if add.button("＋ 添加安排", type="primary", key=f"add_activity_{active}"):
        edit_activity(plan)

    if not activities:
        st.info("还没有每日安排。可以添加景点、交通、住宿或其他事项。")
        return

    start = date.fromisoformat(plan["start_date"])
    for day, items in groupby(activities, key=lambda activity: activity["day"]):
        day_number = (date.fromisoformat(day) - start).days + 1
        st.subheader(f"第 {day_number} 天 · {day}")
        for item in items:
            with st.container(border=True):
                details, edit, remove = st.columns([4, 1, 1], vertical_alignment="center")
                details.caption(item["start_time"] or "时间待定")
                details.text(item["title"])
                if item["place"]:
                    details.text(item["place"])
                if item["notes"]:
                    details.text(item["notes"])
                if edit.button("编辑", key=f"edit_activity_{item['id']}"):
                    edit_activity(plan, item)
                if remove.button("移除", key=f"remove_activity_{item['id']}"):
                    confirm_removal(plan, item)
