import streamlit as st
import base64

from io import BytesIO
from html import escape
from PIL import Image, ImageOps

from database import init_db, get_avatar, update_avatar, get_trip_stats, get_trips, get_travel_summary
from auth import show_auth
from itinerary import show_itineraries
from travel_extras import format_yuan, show_expenses, show_favorites
from footprints import show_footprints
from trips import show_trips, show_create_trip, show_trip_card

st.set_page_config(
    page_title="WanderLog | 记录每一段旅程",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==================== 全局样式 ====================

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;600;700&display=swap');

[data-testid="stToolbar"] {
    display: none !important;
}

.stDeployButton {
    display: none !important;
}

#MainMenu {
    visibility: hidden;
}

footer {
    visibility: hidden;
}

.stApp {
    background-color: #F7F8F4;
    font-family: 'Noto Sans SC', sans-serif;
}

.block-container {
    padding-top: 3.5rem;
    padding-bottom: 3rem;
    max-width: 1500px;
}

[data-testid="stSidebar"] {
    background-color: #193D34;
}

[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] p {
    color: #FFFFFF;
}

[data-testid="stSidebar"] [class*="st-key-nav_"] button {
    background: transparent;
    color: #E4EDE7;
    border: none;
    border-radius: 10px;
    display: flex;
    justify-content: flex-start !important;
    text-align: left;
    gap: 0.75rem;
    padding-inline: 1rem !important;
    min-height: 48px;
    width: 100%;
}

[data-testid="stSidebar"] [class*="st-key-nav_"] button [data-testid="stMarkdownContainer"] {
    text-align: left;
}

[data-testid="stSidebar"] .stButton button:hover {
    background: #365E50;
    color: white;
}

[data-testid="stSidebar"] .stButton button[kind="primary"] {
    background: #365E50;
    color: white;
}

.brand {
    font-size: 29px;
    font-weight: 700;
    color: #FFFFFF;
    letter-spacing: -1px;
}

.brand-subtitle {
    color: #A9C4B5;
    font-size: 11px;
    letter-spacing: 3px;
    margin-bottom: 32px;
}

/* 首页横幅 */

.st-key-home_hero {
    background:
        linear-gradient(90deg, rgba(13, 39, 30, 0.86), rgba(13, 39, 30, 0.24)),
        #193D34
        url('https://images.unsplash.com/photo-1470770841072-f978cf4d019e?w=1600&q=85')
        center / cover no-repeat;
    border-radius: 22px;
    padding: clamp(24px, 5vw, 50px);
    margin-bottom: 25px;
}

.st-key-home_hero .hero-title {
    color: #FFF;
    font-size: clamp(28px, 4vw, 44px);
    font-weight: 700;
    line-height: 1.2;
    margin: 0 0 12px;
    padding: 0;
}

.st-key-home_hero .hero-description {
    color: #E7F0EA;
    font-size: 16px;
    line-height: 1.55;
    margin: 0;
}

.st-key-home_hero .st-key-new_trip button {
    background: #285443;
    color: #FFFFFF;
    border: 1px solid #769B85;
    border-radius: 10px;
    min-height: 44px;
    padding: 0.5rem 1rem;
    font-weight: 650;
}

.st-key-home_hero .st-key-new_trip button:hover {
    background: #346B55;
    color: #FFFFFF;
    border-color: #9AB8A5;
}

/* 数据统计卡片 */

.stat-card {
    background: white;
    border: 1px solid #E4EAE3;
    border-radius: 16px;
    padding: clamp(12px, 1.5vw, 22px);
    height: 160px;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    box-shadow: 0 4px 15px rgba(25,61,52,0.04);
}

.stat-icon {
    font-size: 23px;
    line-height: 1.2;
}

.stat-label {
    font-size: 13px;
    color: #75867C;
    line-height: 1.5;
}

.stat-value {
    font-size: 30px;
    font-weight: 700;
    color: #193D34;
    line-height: 1.2;
    margin-top: auto;
}

/* 旅行推荐卡片：统一尺寸 */

.travel-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 18px;
    align-items: stretch;
    margin-bottom: 15px;
}

.travel-card {
    background: white;
    border-radius: 16px;
    overflow: hidden;
    border: 1px solid #E4EAE3;
    display: flex;
    flex-direction: column;
    min-width: 0;
    box-sizing: border-box;
    transition: transform 0.25s ease,
                box-shadow 0.25s ease;
}

.travel-card:hover {
    transform: translateY(-4px);
    box-shadow: 0 8px 24px rgba(25,61,52,0.10);
}

.travel-card img {
    display: block;
    width: 100%;
    aspect-ratio: 16 / 9;
    object-fit: cover;
}

.travel-content {
    padding: 20px;
    flex: 1;
    display: flex;
    flex-direction: column;
    min-height: 155px;
    box-sizing: border-box;
}

.travel-tag {
    font-size: 11px;
    color: #39765B;
    letter-spacing: 2px;
    min-height: 18px;
}

.travel-title {
    font-size: 21px;
    font-weight: 600;
    margin: 8px 0;
    color: #193D34;
}

.travel-description {
    color: #75867C;
    font-size: 13px;
    line-height: 1.8;
    margin-top: 5px;
}

/* 模块标题 */

.section-title {
    font-size: 23px;
    font-weight: 600;
    color: #193D34;
    margin-top: 28px;
    margin-bottom: 12px;
}

/* 旅行记录空状态 */

.empty-state {
    text-align: center;
    padding: 30px 20px 12px;
}

.empty-icon {
    width: 66px;
    height: 66px;
    border-radius: 50%;
    background: #EDF3EC;
    color: #39765B;
    font-size: 30px;
    display: flex;
    align-items: center;
    justify-content: center;
    margin: 0 auto 16px;
}

.empty-title {
    font-size: 19px;
    font-weight: 600;
    color: #193D34;
    margin-bottom: 10px;
}

.empty-description {
    font-size: 13px;
    color: #75867C;
    line-height: 1.8;
}

.st-key-travel_records {
    background: #FFFFFF;
    border: 1px solid #E4EAE3;
    border-radius: 16px;
    padding: 12px 20px 24px;
}

.st-key-new_trip_diary [data-testid="stButton"] {
    display: flex;
    justify-content: flex-end;
}

.st-key-new_trip_diary button {
    background: #EAF1EB;
    color: #193D34;
    border: 1px solid #CFDFD3;
    border-radius: 8px;
    padding: 0.3rem 0.8rem;
    font-size: 0.9rem;
    min-height: 36px;
}

.st-key-new_trip_diary button:hover {
    background: #DAE8DE;
    color: #193D34;
    border-color: #B4CABB;
}

.st-key-travel_records_heading {
    padding-top: clamp(20px, 3vw, 32px);
}

.st-key-travel_records_heading .section-title {
    margin: 0;
}

/* 页脚 */

.footer {
    text-align: center;
    color: #8C9B91;
    font-size: 12px;
    margin-top: 35px;
    padding: 20px;
}

/* 响应式布局 */

@media (max-width: 1000px) {
    .travel-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}

@media (max-width: 650px) {
    .travel-grid {
        grid-template-columns: 1fr;
    }

    .hero-title {
        font-size: 27px;
    }
}

.profile-header {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 12px;
    min-height: 48px;
}

.profile-avatar {
    width: 44px;
    height: 44px;
    min-width: 44px;
    flex-shrink: 0;
    border-radius: 50%;
    object-fit: cover;
    border: 2px solid #DCE7DF;
}

.profile-default {
    width: 44px;
    height: 44px;
    min-width: 44px;
    flex-shrink: 0;
    border-radius: 50%;
    background: #DCE7DF;
    color: #193D34;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 19px;
    font-weight: 600;
}

.profile-name {
    color: #193D34;
    font-size: 15px;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}

.st-key-account_menu button {
    border-radius: 10px;
    border: 1px solid #E4EAE3;
    color: #193D34;
}

@media (max-width: 1100px) {
    .stat-card {
        padding: 12px;
        height: 150px;
    }

    .stat-label {
        font-size: 12px;
    }

    .stat-value {
        font-size: 25px;
    }

    .travel-title {
        font-size: 17px;
    }

    .travel-content {
        padding: 14px;
    }
}

</style>
""", unsafe_allow_html=True)

# ==================== 用户认证 ====================

init_db()

if "user" not in st.session_state:
    st.session_state.user = None

if st.session_state.user is None:
    show_auth()
    st.stop()

# ==================== 侧边栏 ====================

pages = {
    "首页总览": ":material/home:",
    "旅行足迹": ":material/public:",
    "旅行日记": ":material/menu_book:",
    "行程规划": ":material/event_note:",
    "目的地收藏": ":material/favorite:",
    "消费统计": ":material/payments:"
}

if "page" not in st.session_state:
    st.session_state.page = "首页总览"

with st.sidebar:
    st.markdown("""
    <div class="brand">✳ WanderLog</div>
    <div class="brand-subtitle">YOUR JOURNEY, YOUR STORY</div>
    """, unsafe_allow_html=True)

    for name, icon in pages.items():
        selected = st.session_state.page == name

        if st.button(
            name,
            icon=icon,
            key=f"nav_{name}",
            width="stretch",
            type="primary" if selected else "secondary"
        ):
            st.session_state.page = name
            st.rerun()

    st.divider()

    st.markdown("""
    <div style="color:#A9C4B5;font-size:12px;
    line-height:2;padding:12px;">
        THE WORLD IS YOURS.<br>
        世界很大，出发吧。
    </div>
    """, unsafe_allow_html=True)

    st.caption("WanderLog · Version 0.3")

# ==================== 个人账户 ====================

def account_header():

    user = st.session_state.user
    user_id = user["id"]
    username = escape(user["username"])

    avatar = get_avatar(user_id)

    if avatar:
        encoded = base64.b64encode(
            avatar
        ).decode("utf-8")

        avatar_html = f"""
        <img class="profile-avatar"
        src="data:image/png;base64,{encoded}">
        """
    else:
        avatar_html = f"""
        <div class="profile-default">
            {username[0].upper()}
        </div>
        """

    left, profile, menu = st.columns(
        [6, 2, 1.3],
        vertical_alignment="center"
    )

    with left:
        st.caption(
            "WANDERLOG / YOUR WORKSPACE"
        )

    with profile:
        st.markdown(
            f'<div class="profile-header">'
            f'{avatar_html.strip()}'
            f'<div class="profile-name">{username}</div>'
            f'</div>',
            unsafe_allow_html=True
        )

    with menu:

        with st.container(key="account_menu"):

            with st.popover(
                "账户",
                use_container_width=True
            ):

                st.markdown("**个人账户**")

                st.caption(
                    f"用户名：{user['username']}"
                )

                st.divider()

                uploaded = st.file_uploader(
                    "更换头像",
                    type=["jpg", "jpeg", "png"],
                    key="avatar_upload"
                )

                if uploaded is not None:

                    if uploaded.size > 2 * 1024 * 1024:
                        st.error("图片不能超过2 MB。")

                    else:
                        try:
                            with Image.open(uploaded) as source:

                                if (
                                    source.width * source.height
                                    > 20_000_000
                                ):
                                    raise ValueError("图片分辨率过大")

                                image = ImageOps.exif_transpose(
                                    source
                                ).convert("RGB")

                                image = ImageOps.fit(
                                    image,
                                    (256, 256)
                                )

                            st.image(image, width=100)

                            if st.button(
                                "保存头像",
                                key="save_avatar",
                                use_container_width=True
                            ):

                                buffer = BytesIO()

                                image.save(
                                    buffer,
                                    format="PNG"
                                )

                                update_avatar(
                                    user_id,
                                    buffer.getvalue()
                                )

                                st.rerun()

                        except Exception:
                            st.error("图片无法读取，请更换图片。")

                if avatar:
                    if st.button(
                        "恢复默认头像",
                        use_container_width=True
                    ):
                        update_avatar(user_id, None)
                        st.rerun()

                st.divider()

                if st.button(
                    "退出登录",
                    use_container_width=True
                ):
                    st.session_state.clear()
                    st.rerun()

# ==================== 统计卡片 ====================

def stat_card(icon, label, value):
    st.markdown(f"""
    <div class="stat-card">
        <div class="stat-icon">{icon}</div>
        <div class="stat-label">{label}</div>
        <div class="stat-value">{value}</div>
    </div>
    """, unsafe_allow_html=True)


# ==================== 旅行推荐卡片 ====================

def travel_card(image, tag, title, description):
    return f"""
    <div class="travel-card">
        <img src="{image}" alt="{title}">
        <div class="travel-content">
            <div class="travel-tag">{tag}</div>
            <div class="travel-title">{title}</div>
            <div class="travel-description">
                {description}
            </div>
        </div>
    </div>
    """


# ==================== 我的旅行记录 ====================

def travel_records():
    with st.container(key="travel_records_heading"):
        st.markdown('<div class="section-title">我的旅行记录</div>', unsafe_allow_html=True)

    st.caption("MY JOURNEYS · 收藏每一段回忆")
    records = get_trips(st.session_state.user["id"])
    if records:
        for trip in records:
            show_trip_card(trip)
    else:
        with st.container(key="travel_records"):
            st.markdown("""
            <div class="empty-state">
                <div class="empty-icon">✈</div>
                <div class="empty-description">还没有旅行记录。</div>
            </div>
            """, unsafe_allow_html=True)


# ==================== 发现下一站 ====================

def destination_inspiration():

    st.markdown("""
    <div class="section-title">发现下一站</div>
    """, unsafe_allow_html=True)

    st.caption("DESTINATION INSPIRATION · 旅行灵感")

    destinations = [
        (
            "https://images.unsplash.com/photo-1545569341-9eb8b30979d9?w=800&q=80",
            "JAPAN",
            "京都 · 古都漫游",
            "穿过静谧的街道，在古老寺院与四季风景中寻找生活的诗意。"
        ),
        (
            "https://images.unsplash.com/photo-1512453979798-5ea266f8880c?w=800&q=80",
            "UNITED ARAB EMIRATES",
            "迪拜 · 城市探索",
            "探索现代建筑、城市天际线与沙漠风光。"
        ),
        (
            "https://images.unsplash.com/photo-1464822759023-fed622ff2c3b?w=800&q=80",
            "NATURE",
            "山野 · 自然之旅",
            "远离城市喧嚣，在山川与旷野之间感受自由。"
        )
    ]

    cards = "".join(
        travel_card(*destination)
        for destination in destinations
    )

    st.html(
        f'<div class="travel-grid">{cards}</div>'
    )


# ==================== 首页 ====================

def home():

    with st.container(key="home_hero"):
        st.html("""
        <h1 class="hero-title">记录你的下一段旅程</h1>
        <p class="hero-description">保存到访地点、旅行故事和照片。</p>
        """)
        if st.button("＋ 新建旅行记录", key="new_trip", type="primary", width="content"):
            show_create_trip()

    user_id = st.session_state.user["id"]
    stats = get_trip_stats(user_id)
    summary = get_travel_summary(user_id)
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        stat_card("✈️", "旅行次数", str(stats["trip_count"]))

    with col2:
        stat_card("📍", "到访行政区", str(stats["region_count"]))

    with col3:
        stat_card("♡", "目的地收藏", str(summary["favorite_count"]))

    with col4:
        stat_card("💳", "累计消费", format_yuan(summary["expense_cents"]))

    # 优先展示个人旅行记录
    travel_records()

    # 旅行灵感放在个人记录下方
    destination_inspiration()

    st.markdown("""
    <div class="footer">
        © 2026 WanderLog · Designed for curious minds.
    </div>
    """, unsafe_allow_html=True)


# ==================== 页面路由 ====================

page = st.session_state.page

if page == "首页总览":
    home()

elif page == "旅行足迹":
    show_footprints()

elif page == "目的地收藏":
    show_favorites()

elif page == "消费统计":
    show_expenses()

elif page == "行程规划":
    show_itineraries()

elif page == "旅行日记":
    show_trips()

else:
    st.caption("WANDERLOG / WORKSPACE")
    st.title(page)
    st.info("该功能正在开发中。")