"""Online Auction System - Streamlit entry point.   Run:  streamlit run app.py"""
from datetime import datetime

import streamlit as st

st.set_page_config(page_title="AuctionHub - Online Auction System", page_icon="🔨", layout="wide")

import auction as A                       # noqa: E402
import auth                               # noqa: E402
from config import APP_TITLE, SYNC_INTERVAL  # noqa: E402
from database import init_db              # noqa: E402
from seed import ensure_datasets, seed_database  # noqa: E402
from ui import inject_css                 # noqa: E402
from views import admin, buyer, insights, public, seller  # noqa: E402


@st.cache_resource
def bootstrap() -> bool:
    ensure_datasets()
    init_db()
    seed_database()          # only fills an empty database
    return True


@st.fragment(run_every=SYNC_INTERVAL)
def auction_watcher():
    """Runs in the background: starts/ends auctions and picks winners automatically."""
    if A.sync_auctions():
        st.rerun()
    st.caption(f"🔄 Auctions synced {datetime.now():%H:%M:%S}")


def logout():
    st.session_state.pop("user", None)
    for k in [k for k in st.session_state if k.startswith("sel_")]:
        st.session_state.pop(k)
    st.rerun()


bootstrap()
A.sync_auctions()
inject_css()

user = st.session_state.get("user")
if user:                                   # re-validate the session against the database
    fresh = auth.get_user(user["id"])
    if not fresh or not fresh["is_active"]:
        st.session_state.pop("user", None)
        user = None
        st.warning("Your session ended because the account is unavailable.")

P = st.Page
if user is None:
    pages = [P(public.home_page, title="Home", icon="🏠", url_path="home", default=True),
             P(public.login_page, title="Login", icon="🔐", url_path="login"),
             P(public.register_page, title="Register", icon="📝", url_path="register")]
elif user["role"] == "buyer":
    pages = [P(buyer.browse_page, title="Browse Auctions", icon="🛍️", url_path="browse", default=True),
             P(buyer.recommendations_page, title="Recommended For You", icon="🎯", url_path="recommended"),
             P(buyer.my_bids_page, title="My Bids", icon="📋", url_path="my-bids"),
             P(buyer.won_page, title="Won Auctions", icon="🏆", url_path="won"),
             P(insights.insights_page, title="AI Insights", icon="🤖", url_path="insights")]
elif user["role"] == "seller":
    pages = [P(seller.dashboard_page, title="Dashboard", icon="📊", url_path="dashboard", default=True),
             P(seller.add_product_page, title="Add Product", icon="➕", url_path="add-product"),
             P(seller.my_products_page, title="My Products", icon="📦", url_path="my-products"),
             P(seller.received_bids_page, title="Received Bids", icon="💰", url_path="received-bids"),
             P(insights.insights_page, title="AI Insights", icon="🤖", url_path="insights")]
else:
    pages = [P(admin.overview_page, title="Overview", icon="🛡️", url_path="overview", default=True),
             P(admin.users_page, title="Manage Users", icon="👥", url_path="users"),
             P(admin.auctions_page, title="Products & Auctions", icon="📦", url_path="auctions"),
             P(admin.bidding_page, title="Bidding Activity", icon="🔨", url_path="bidding"),
             P(admin.fraud_page, title="Fraud Detection", icon="🕵️", url_path="fraud"),
             P(admin.reports_page, title="Reports", icon="📑", url_path="reports"),
             P(insights.insights_page, title="AI Insights", icon="🤖", url_path="insights")]

nav = st.navigation(pages)
with st.sidebar:
    st.markdown(f"## 🔨 {APP_TITLE}")
    if user:
        st.markdown(f"<div class='user-chip'>👤 <b>{user['username']}</b><br>"
                    f"<small>{user['role'].title()} account</small></div>", unsafe_allow_html=True)
        if st.button("Logout", key="logout_btn"):
            logout()
    auction_watcher()
nav.run()
