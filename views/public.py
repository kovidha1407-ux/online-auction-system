"""Pages visible before login: home, login, registration."""
import time

import streamlit as st

import auction as A
import auth
from config import APP_TITLE, CATEGORIES
from ui import get_image
from utils import esc, money, time_left_text


def home_page():
    st.markdown(f"<div class='hero'><h1>🔨 Welcome to {APP_TITLE}</h1>"
                "<p>Bid on unique items, sell your own, and let AI predict prices and spot suspicious "
                "bidding. Every auction starts and ends automatically.</p></div>", unsafe_allow_html=True)
    s = A.platform_stats()
    c = st.columns(4)
    c[0].metric("Live auctions", s["live"])
    c[1].metric("Total bids", s["bids"])
    c[2].metric("Registered users", s["buyers"] + s["sellers"])
    c[3].metric("Items sold", s["sold"])
    st.subheader("⏳ Ending soon")
    df = A.list_products(status="active", sort="Ending soon").head(3)
    if df.empty:
        st.info("No live auctions right now.")
    cols = st.columns(3)
    for col, p in zip(cols, df.to_dict("records")):
        with col:
            with st.container(border=True):
                st.image(get_image(p))
                st.markdown(f"<div class='card-title'>{esc(p['title'])}</div>"
                            f"<div class='price'>{money(p['current_price'])}</div>"
                            f"<div class='muted'>🔨 {int(p['bid_count'])} bids · ⏳ {time_left_text(p['end_time'])}</div>",
                            unsafe_allow_html=True)
    st.info("👈 Use **Login** or **Register** in the sidebar to start bidding or selling.")
    with st.expander("🔑 Demo accounts (for the project demonstration)"):
        st.markdown("""
| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `Admin@123` |
| Seller | `techhub`, `vintage_vault`, `art_gallery_hub` | `Pass@1234` |
| Buyer | `alice`, `bob`, `charlie`, `diana`, `eric`, `farah` | `Pass@1234` |
| Buyer (planted suspicious pattern) | `bidmaster99`, `dealhunter77` | `Pass@1234` |
""")


def login_page():
    st.title("🔐 Login")
    left, mid, _ = st.columns([1, 1.3, 1])
    with mid:
        locked_until = st.session_state.get("lock_until", 0)
        if time.time() < locked_until:
            st.error(f"Too many failed attempts. Try again in {int(locked_until - time.time())} s.")
            return
        with st.form("login_form"):
            ident = st.text_input("Username or email")
            pwd = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", type="primary")
        if submitted:
            user, msg = auth.authenticate(ident, pwd)
            if user:
                st.session_state.pop("fails", None)
                st.session_state["user"] = user
                st.rerun()
            fails = st.session_state.get("fails", 0) + 1
            st.session_state["fails"] = fails
            if fails >= 5:
                st.session_state["lock_until"] = time.time() + 60
                st.session_state["fails"] = 0
            st.error(msg)


def register_page():
    st.title("📝 Create an account")
    _, mid, _ = st.columns([1, 1.5, 1])
    with mid:
        with st.form("register_form"):
            username = st.text_input("Username", help="3-20 letters, digits or underscore")
            email = st.text_input("Email")
            role_label = st.radio("I want to", ["Buy items (Buyer)", "Sell items (Seller)"], horizontal=True)
            interests = st.multiselect("Interests (helps AI recommendations)", CATEGORIES)
            pwd = st.text_input("Password", type="password", help="Min 8 chars with a letter and a digit")
            confirm = st.text_input("Confirm password", type="password")
            submitted = st.form_submit_button("Register", type="primary")
        if submitted:
            role = "buyer" if role_label.startswith("Buy") else "seller"
            ok, msg = auth.register_user(username, email, pwd, confirm, role, interests)
            (st.success if ok else st.error)(msg)
