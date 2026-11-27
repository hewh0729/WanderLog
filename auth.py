
import streamlit as st
from database import register_user, login_user


def show_auth():

    st.markdown("""
    <style>
    [data-testid="stSidebar"] {
        display: none;
    }

    .auth-cover {
        min-height: 650px;
        border-radius: 24px;
        padding: 45px;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        color: white;
        background:
            linear-gradient(
                180deg,
                rgba(15, 40, 30, 0.25),
                rgba(15, 40, 30, 0.8)
            ),
            url('https://images.unsplash.com/photo-1470770841072-f978cf4d019e?w=1200&q=85');
        background-size: cover;
        background-position: center;
    }

    .auth-brand {
        font-size: 30px;
        font-weight: 700;
    }

    .auth-slogan {
        font-size: 36px;
        font-weight: 700;
        line-height: 1.6;
    }

    .auth-small {
        font-size: 13px;
        letter-spacing: 3px;
        color: #D5E7D8;
        margin-top: 15px;
    }

    .auth-title {
        font-size: 36px;
        font-weight: 700;
        color: #193D34;
        margin-top: 55px;
    }

    .auth-subtitle {
        font-size: 15px;
        color: #75867C;
        margin-bottom: 30px;
    }

    [data-testid="stFormSubmitButton"] button {
        background: #193D34;
        color: white;
        border: none;
        min-height: 48px;
        border-radius: 10px;
    }

    [data-testid="stFormSubmitButton"] button:hover {
        background: #365E50;
        color: white;
    }
    </style>
    """, unsafe_allow_html=True)

    left, space, right = st.columns([1.2, 0.12, 1])

    with left:
        st.markdown("""
        <div class="auth-cover">
            <div>
                <div class="auth-brand">
                    ✳ WanderLog
                </div>
                <div class="auth-small">
                    YOUR JOURNEY, YOUR STORY
                </div>
            </div>
            <div>
                <div class="auth-slogan">
                    世界很大，<br>
                    故事未完。
                </div>
                <div class="auth-small">
                    EVERY JOURNEY TELLS A STORY.
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    with right:

        st.markdown("""
        <div class="auth-title">欢迎来到 WanderLog</div>
        <div class="auth-subtitle">
            记录足迹，收藏回忆，探索下一站。
        </div>
        """, unsafe_allow_html=True)

        login_tab, register_tab = st.tabs(
            ["登录账户", "注册账户"]
        )

        with login_tab:

            with st.form("login_form"):

                username = st.text_input(
                    "用户名",
                    placeholder="请输入用户名"
                )

                password = st.text_input(
                    "密码",
                    type="password",
                    placeholder="请输入密码"
                )

                submitted = st.form_submit_button(
                    "登录 WanderLog",
                    use_container_width=True
                )

                if submitted:

                    user = login_user(
                        username, password
                    )

                    if user:
                        st.session_state.user = user
                        st.session_state.page = "首页总览"
                        st.rerun()
                    else:
                        st.error("用户名或密码错误。")

        with register_tab:

            with st.form("register_form"):

                username = st.text_input(
                    "设置用户名",
                    placeholder="至少3个字符"
                )

                password = st.text_input(
                    "设置密码",
                    type="password",
                    placeholder="至少8个字符"
                )

                confirm = st.text_input(
                    "确认密码",
                    type="password",
                    placeholder="再次输入密码"
                )

                submitted = st.form_submit_button(
                    "创建我的账户",
                    use_container_width=True
                )

                if submitted:

                    if password != confirm:
                        st.error("两次输入的密码不一致。")

                    else:
                        success, message = register_user(
                            username, password
                        )

                        if success:
                            st.success(message)
                        else:
                            st.error(message)

        st.caption(
            "© 2026 WanderLog · Your journey starts here."
        )
