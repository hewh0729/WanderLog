import streamlit as st
from datetime import date
from html import escape
from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError
from geography import (
    get_countries,
    get_subdivisions,
    get_country_label,
    JAPAN_NAMES
)

from database import (
    MAX_TRIP_PHOTOS,
    create_trip,
    get_trips,
    get_trip,
    update_trip,
    get_trip_stats
)


# ==================== 新建旅行 ====================

@st.dialog("新建旅行记录", width="large")
def show_create_trip(itinerary=None):
    trip_form(itinerary=itinerary)


@st.dialog("旅行记录", width="large")
def show_linked_trip(trip_id):
    trip = get_trip(st.session_state.user["id"], trip_id)
    if trip is None:
        st.error("这条旅行记录已不存在。")
        return
    show_trip_card(trip, actions=False)


@st.dialog("编辑旅行记录", width="large")
def show_edit_trip(trip_id):
    trip = get_trip(st.session_state.user["id"], trip_id)
    if trip is None:
        st.error("这条旅行记录已不存在。")
        return
    trip_form(trip)


def trip_form(trip=None, itinerary=None):
    existing = trip or {}
    if itinerary is not None:
        existing = {
            "title": itinerary["title"],
            "start_date": itinerary["start_date"],
            "end_date": itinerary["end_date"],
            "city_name": itinerary["destination"].strip()[:100],
        }
        st.caption(f"来自行程「{itinerary['title']}」。请确认城市，并选择国家和行政区。")
    countries = get_countries()
    saved_country = existing.get("country", "")
    saved_region = existing.get("region_code")
    country_options = list(countries)
    default_country = next(
        (code for code, label in countries.items()
         if label == saved_country or label.split("（")[0] == saved_country),
        None,
    )
    form_key = f"trip_{existing.get('id', 'new')}"


    title = st.text_input(
        "旅行名称",
        value=existing.get("title", ""),
        placeholder="例如：上海七日游"
    )

    col1, col2, city_col = st.columns(3)

    with col1:

        country_code = st.selectbox(
            "国家或地区",
            options=country_options,
            format_func=get_country_label,
            index=country_options.index(default_country) if default_country else None,
            placeholder="请选择国家或地区"
        )

    regions = (
        get_subdivisions(country_code)
        if country_code else []
    )

    region_map = {
        region["id"]: region
        for region in regions
    }

    region_options = list(region_map)
    default_region = saved_region
    if trip and country_code == default_country and not saved_region:
        if existing["city"] == "全国":
            default_region = f"{country_code}.ALL"

    region_label = {
        "CN": "省级行政区",
        "JP": "都道府县",
        "US": "州／联邦特区",
        "CA": "省／地区",
        "AU": "州／领地",
        "DE": "联邦州",
        "FR": "大区",
    }.get(country_code, "行政区")

    with col2:

        region_id = st.selectbox(
            region_label,
            options=region_options,
            format_func=lambda cid: (
                region_map[cid]["name"]
            ),
            index=region_options.index(default_region) if default_region in region_map else None,
            placeholder=f"请选择{region_label}",
            disabled=not regions,
            key=f"{form_key}_region_{country_code}"
        )

    keep_legacy_location = bool(trip and country_code == default_country and not saved_region and region_id is None)
    if keep_legacy_location:
        st.caption(f"当前地点为 {saved_country} · {existing['city']}。选择{region_label}可更新地点。")

    with city_col:
        city_name = st.text_input("城市名称（选填）", value=existing.get("city_name", ""), max_chars=100)

    col3, col4 = st.columns(2)

    with col3:

        start_date = st.date_input(
            "出发日期",
            value=date.fromisoformat(existing["start_date"]) if "start_date" in existing else date.today(),
            min_value=date(1900, 1, 1), max_value=date(2100, 12, 31)
        )

    with col4:

        end_date = st.date_input(
            "结束日期",
            value=date.fromisoformat(existing["end_date"]) if "end_date" in existing else date.today(),
            min_value=date(1900, 1, 1), max_value=date(2100, 12, 31)
        )

    description = st.text_area(
        "旅行故事",
        value=existing.get("description") or "",
        placeholder="记录沿途的风景、心情和故事……",
        height=180
    )

    current_photos = existing.get("photos", [])
    removed = []
    if current_photos:
        for offset in range(0, len(current_photos), 3):
            for index, column in enumerate(st.columns(3), start=offset):
                if index < len(current_photos):
                    column.image(current_photos[index], caption=f"照片 {index + 1}", width="stretch")
        removed = st.multiselect(
            "移除已保存的照片",
            range(len(current_photos)),
            format_func=lambda index: f"照片 {index + 1}",
        )

    uploads = st.file_uploader(
        "旅行照片（选填）",
        type=["jpg", "jpeg", "png", "webp"],
        accept_multiple_files=True,
        max_upload_size=10,
        help=f"每条记录最多 {MAX_TRIP_PHOTOS} 张，每张最大 10 MB。",
    )
    kept_photos = [image for index, image in enumerate(current_photos) if index not in removed]
    photo_count = len(kept_photos) + len(uploads)
    st.caption(f"保存后 {photo_count} / {MAX_TRIP_PHOTOS} 张照片")
    if photo_count > MAX_TRIP_PHOTOS:
        st.error("每条记录最多保存 10 张照片。请移除几张后再保存。")

    submitted = st.button(
        "保存旅行记录",
        disabled=photo_count > MAX_TRIP_PHOTOS,
        type="primary",
        use_container_width=True
    )

    if submitted:

        if not title.strip():
            st.error("请填写旅行名称。")

        elif not country_code and not keep_legacy_location:
            st.error("请选择国家或地区。")

        elif region_id is None and not keep_legacy_location:
            st.error(f"请选择{region_label}。")

        elif end_date < start_date:
            st.error("结束日期不能早于出发日期。")

        else:

            try:
                photos = kept_photos + [prepare_trip_photo(photo) for photo in uploads]
            except ValueError as error:
                st.error(str(error))
                return

            selected_region = existing if keep_legacy_location else region_map[region_id]
            values = dict(
                user_id=st.session_state.user["id"],
                title=title.strip(),
                country=saved_country if keep_legacy_location else countries[country_code],
                city=existing["city"] if keep_legacy_location else selected_region["name"],
                region_code=None if region_id is None or region_id.endswith(".ALL") else region_id,
                start_date=start_date,
                end_date=end_date,
                description=description,
                city_name=city_name.strip(),
                photos=photos,
                latitude=selected_region["latitude"],
                longitude=selected_region["longitude"],
            )
            if trip:
                if not update_trip(trip_id=trip["id"], **values):
                    st.error("这条旅行记录已不存在。")
                    return
            else:
                try:
                    create_trip(**values, itinerary_id=itinerary["id"] if itinerary is not None else None)
                except ValueError as error:
                    st.error(str(error))
                    return

            st.rerun()


def prepare_trip_photo(photo):
    if photo.size > 10 * 1024 * 1024:
        raise ValueError("照片不能超过 10 MB。")

    try:
        with Image.open(BytesIO(photo.getvalue())) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > 25_000_000:
                raise ValueError("请选择不超过 2500 万像素的 JPG、PNG 或 WebP 照片。")
            image = ImageOps.exif_transpose(image)
            image.thumbnail((1600, 1600))
            output = BytesIO()
            image.convert("RGB").save(output, format="JPEG", quality=88)
            return output.getvalue()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as error:
        raise ValueError("无法读取这张照片，请换一张图片。") from error


# ==================== 旅行日记页面 ====================

def show_trips():

    st.caption("WANDERLOG / MY JOURNEYS")

    left, right = st.columns([3, 2], vertical_alignment="center")

    with left:
        st.title("我的旅行日记")
        st.caption("记录每一次出发，珍藏每一段回忆。")

    with right:
        if st.button(
            "＋ 新建旅行",
            type="secondary",
            key="new_trip_diary",
            width="content"
        ):
            show_create_trip()

    user_id = st.session_state.user["id"]

    trips = get_trips(user_id)

    stats = get_trip_stats(user_id)

    c1, c2, c3 = st.columns(3)

    c1.metric("旅行次数", stats["trip_count"])
    c2.metric("到访行政区", stats["region_count"])
    c3.metric("国家或地区", stats["country_count"])

    st.divider()

    search = st.text_input(
        "搜索旅行记录",
        placeholder="输入旅行名称、国家、行政区或城市……",
        label_visibility="collapsed"
    )

    if search:
        keyword = search.strip().lower()

        trips = [
            trip for trip in trips
            if keyword in trip["title"].lower()
            or keyword in trip["country"].lower()
            or keyword in trip_region_name(trip).lower()
            or keyword in trip["city"].lower()
            or keyword in trip["city_name"].lower()
        ]

    if not trips:

        st.markdown("""
        <div style="
            background:white;
            border:1px solid #E4EAE3;
            border-radius:20px;
            padding:60px 20px;
            text-align:center;
        ">
            <div style="font-size:42px;">✈</div>
            <h3 style="color:#193D34;">
                每一段旅程，都值得记录
            </h3>
            <p style="color:#75867C;">
                暂无符合条件的旅行记录。
            </p>
        </div>
        """, unsafe_allow_html=True)

        return

    for trip in trips:
        show_trip_card(trip)


def trip_region_name(trip):
    code = trip.get("region_code") or ""
    if code.startswith("JP."):
        return JAPAN_NAMES.get(code[3:], trip["city"])
    return trip["city"]


def show_trip_card(trip, actions=True):
    with st.container(border=True):
        title = escape(trip["title"])
        location = " · ".join(escape(part) for part in (trip["country"], trip_region_name(trip), trip["city_name"]) if part)
        description = escape(trip["description"] or "")

        photos = trip["photos"]
        if len(photos) == 1:
            st.image(photos[0], width="stretch")
        elif photos:
            for offset in range(0, len(photos), 3):
                for column, image in zip(st.columns(3), photos[offset:offset + 3]):
                    column.image(image, width="stretch")

        st.markdown(f"""
            <div style="
                color:#39765B;
                font-size:12px;
                letter-spacing:2px;
            ">
                {location}
            </div>
            <h3 style="color:#193D34;">
                {title}
            </h3>
            <p style="color:#75867C;font-size:13px;">
                {trip["start_date"]} — {trip["end_date"]}
            </p>
            <p style="color:#52675C;">
                {description}
            </p>
        """, unsafe_allow_html=True)
        if actions:
            with st.container(horizontal=True):
                if st.button("编辑记录", key=f"edit_trip_{trip['id']}", width="content"):
                    show_edit_trip(trip["id"])
                if trip.get("itinerary_id") and st.button(
                    "查看关联行程", key=f"trip_itinerary_{trip['id']}", width="content"
                ):
                    st.session_state.pending_itinerary = trip["itinerary_id"]
                    st.session_state.page = "行程规划"
                    st.rerun()
