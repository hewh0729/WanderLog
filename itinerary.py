from datetime import date, time
from itertools import groupby

import streamlit as st

from database import get_itinerary_trip_id
from trips import show_create_trip, show_linked_trip

from itinerary_import import MAX_TEXT, parse_itinerary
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
    import_key = f"itinerary_import_{existing.get('id', 'new')}"
    with st.expander("从文本或 Markdown 导入"):
        pasted = st.text_area(
            "粘贴行程规划",
            placeholder="示例：目的地：南京\n2026-12-05\n- 09:30 明孝陵",
            max_chars=MAX_TEXT,
            key=f"{import_key}_text",
        )
        uploaded = st.file_uploader("或上传 Markdown 文件", type=["md", "markdown"], max_upload_size=1,
                                    key=f"{import_key}_file")
        process, clear = st.columns(2)
        if process.button("识别并生成摘要", key=f"{import_key}_parse"):
            try:
                if pasted.strip() and uploaded:
                    raise ValueError("请只保留一种来源：粘贴文字或上传文件。")
                text = uploaded.getvalue().decode("utf-8-sig") if uploaded else pasted
                parsed = parse_itinerary(
                    text,
                    fallback_start=date.fromisoformat(existing["start_date"]) if existing else None,
                    fallback_destination=existing.get("destination", ""),
                )
            except UnicodeDecodeError:
                st.error("请上传 UTF-8 编码的 Markdown 文件。")
            except ValueError as error:
                st.error(str(error))
            else:
                previous = st.session_state.get(import_key, {})
                st.session_state[import_key] = {**parsed, "revision": previous.get("revision", 0) + 1}
        if clear.button("清除导入预览", key=f"{import_key}_clear"):
            st.session_state.pop(import_key, None)

        draft = st.session_state.get(import_key, {})
        activities = draft.get("activities", ())
        if draft:
            st.success(f"已整理 {len(activities)} 项安排。确认下方信息后保存。")
            if draft["unplaced"]:
                st.warning(f"有 {draft['unplaced']} 项未识别到日期，已放入备注供你核对。")
            if activities:
                st.dataframe(
                    [{"日期": day, "时间": at or "待定", "安排": title, "地点": place, "备注": notes}
                     for day, at, title, place, notes in activities],
                    hide_index=True, width="stretch",
                )

    defaults = {**existing}
    for field in ("title", "destination", "notes"):
        if draft.get(field):
            defaults[field] = draft[field]
    for field, import_field in (("start_date", "start"), ("end_date", "end")):
        if draft.get(import_field):
            defaults[field] = draft[import_field].isoformat()
    form_key = f"itinerary_details_{import_key}_{draft.get('revision', 0)}"
    with st.form(form_key):
        title = st.text_input("行程名称", value=defaults.get("title", ""), max_chars=100)
        destination = st.text_input("目的地", value=defaults.get("destination", ""), max_chars=120)
        left, right = st.columns(2)
        start = left.date_input(
            "出发日期", date.fromisoformat(defaults.get("start_date", today)),
            min_value=MIN_DATE, max_value=MAX_DATE,
        )
        end = right.date_input(
            "结束日期", date.fromisoformat(defaults.get("end_date", today)),
            min_value=MIN_DATE, max_value=MAX_DATE,
        )
        notes = st.text_area("行程备注（选填）", value=defaults.get("notes", ""))
        submitted = st.form_submit_button("保存行程", type="primary")

    if submitted:
        if not title.strip() or not destination.strip():
            st.error("请填写行程名称和目的地。")
            return
        try:
            itinerary_id = save_itinerary(
                _user_id(), title.strip(), destination.strip(), start, end, notes.strip(),
                itinerary_id=existing.get("id"), activities=activities,
            )
        except ValueError as error:
            st.error(str(error))
            return
        st.session_state.pop(import_key, None)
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
        st.session_state.pop("itinerary_import_new", None)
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
    trip_id = get_itinerary_trip_id(_user_id(), active)

    with st.container(border=True):
        st.subheader(plan["title"])
        st.caption(f"{plan['destination']} · {plan['start_date']} 至 {plan['end_date']}")
        if plan["notes"]:
            st.text(plan["notes"])
        with st.container(horizontal=True):
            if trip_id is None:
                if st.button("创建旅行记录", type="primary", key=f"create_trip_from_itinerary_{active}"):
                    show_create_trip(plan)
            elif st.button("查看旅行记录", type="primary", key=f"view_itinerary_trip_{active}"):
                show_linked_trip(trip_id)
            if st.button("编辑行程", key=f"edit_itinerary_{active}"):
                st.session_state.pop(f"itinerary_import_{active}", None)
                edit_itinerary(plan)
            if st.button("删除行程", key=f"delete_itinerary_{active}"):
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
