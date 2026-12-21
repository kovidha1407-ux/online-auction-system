"""Buyer dashboard pages."""
import plotly.express as px
import streamlit as st

import auction as A
import auth
import charts
import ml
from components import product_detail
from config import CATEGORIES, CONDITIONS, CURRENCY
from ui import product_grid, require_role
from utils import money

PAGE_SIZE = 9
STATUS_MAP = {"Live auctions": "active", "Upcoming": "scheduled", "Ended": "closed"}


def browse_page():
    require_role("buyer")
    st.title("🛍️ Browse Auctions")
    sel = st.session_state.get("sel_browse")
    if sel:
        product_detail(sel, "sel_browse")
        return
    with st.expander("🔎 Search & filters", expanded=True):
        c1, c2, c3, c4 = st.columns([2, 1.2, 1.2, 1.2])
        search = c1.text_input("Search", placeholder="e.g. camera, saree, laptop")
        cat = c2.selectbox("Category", ["All"] + CATEGORIES)
        cond = c3.selectbox("Condition", ["All"] + CONDITIONS)
        status = STATUS_MAP[c4.selectbox("Status", list(STATUS_MAP))]
        c5, c6, c7 = st.columns(3)
        min_p = c5.number_input(f"Min price ({CURRENCY})", min_value=0.0, value=0.0, step=500.0)
        max_p = c6.number_input(f"Max price ({CURRENCY}, 0 = no limit)", min_value=0.0, value=0.0, step=500.0)
        sort = c7.selectbox("Sort by", list(A.SORTS))
    df = A.list_products(search, cat, cond, status, sort)
    df = df[df["current_price"] >= min_p]
    if max_p > 0:
        df = df[df["current_price"] <= max_p]
    st.caption(f"{len(df)} auction(s) found")
    if df.empty:
        st.info("No auctions match your filters.")
        return
    pages = max((len(df) - 1) // PAGE_SIZE + 1, 1)
    page = st.number_input("Page", 1, pages, 1) if pages > 1 else 1
    product_grid(df.iloc[(page - 1) * PAGE_SIZE: page * PAGE_SIZE], "sel_browse", "browse")


def my_bids_page():
    user = require_role("buyer")
    st.title("📋 My Bidding History")
    summary = A.user_bid_summary(user["id"])
    if summary.empty:
        st.info("You haven't placed any bids yet. Head to **Browse Auctions**!")
        return
    c = st.columns(4)
    c[0].metric("Total bids", int(summary["my_bids"].sum()))
    c[1].metric("Auctions joined", len(summary))
    c[2].metric("Currently leading", int((summary["outcome"] == "🟢 Leading").sum()))
    c[3].metric("Auctions won", int((summary["outcome"] == "🏆 Won").sum()))
    show = summary[["title", "category", "my_bids", "my_highest", "highest", "outcome", "end_time"]].rename(
        columns={"title": "Item", "category": "Category", "my_bids": "My bids", "my_highest": "My highest",
                 "highest": "Top bid", "outcome": "Status", "end_time": "Ends"})
    st.dataframe(show, hide_index=True, column_config={
        "My highest": st.column_config.NumberColumn(format=f"{CURRENCY}%.2f"),
        "Top bid": st.column_config.NumberColumn(format=f"{CURRENCY}%.2f")})
    live = summary[summary["status"] == "active"]
    if not live.empty:
        d = live.melt(id_vars="title", value_vars=["my_highest", "highest"], var_name="type", value_name="amount")
        d["type"] = d["type"].map({"my_highest": "My highest bid", "highest": "Current top bid"})
        fig = px.bar(d, x="title", y="amount", color="type", barmode="group",
                     title="My bids vs current top bid (live auctions)", labels={"title": "", "amount": CURRENCY})
        st.plotly_chart(charts._style(fig), key="mybids_chart")
    with st.expander("Full bid-by-bid history"):
        st.dataframe(A.user_bid_history(user["id"]), hide_index=True)


def won_page():
    user = require_role("buyer")
    st.title("🏆 Auctions I Won")
    won = A.won_auctions(user["id"])
    if won.empty:
        st.info("No wins yet - keep bidding!")
        return
    c = st.columns(3)
    c[0].metric("Items won", len(won))
    c[1].metric("Total spent", money(won["winning_amount"].sum()))
    c[2].metric("Saved vs. starting+markup",
                f"{(won['winning_amount'] / won['starting_price']).mean():.2f}x start price")
    st.dataframe(won.rename(columns={"title": "Item", "category": "Category", "seller": "Seller",
                                     "winning_amount": "Winning bid", "starting_price": "Start price",
                                     "declared_at": "Won on"}).drop(columns="product_id"),
                 hide_index=True, column_config={
        "Winning bid": st.column_config.NumberColumn(format=f"{CURRENCY}%.2f"),
        "Start price": st.column_config.NumberColumn(format=f"{CURRENCY}%.2f")})


def recommendations_page():
    user = require_role("buyer")
    st.title("🎯 Recommended For You")
    sel = st.session_state.get("sel_reco")
    if sel:
        product_detail(sel, "sel_reco")
        return
    current = [i for i in (auth.get_user(user["id"])["interests"] or "").split(",") if i]
    with st.expander("Your interests", expanded=not current):
        picked = st.multiselect("Categories you like", CATEGORIES, default=current)
        if st.button("Save interests"):
            auth.update_interests(user["id"], picked)
            st.success("Interests saved.")
            st.rerun()
    recs = ml.recommend_products(user["id"], n=6)
    if recs.empty:
        st.info("Nothing to recommend right now.")
        return
    st.caption("Content-based AI: TF-IDF similarity between your bid history/interests and live listings, "
               "blended with popularity.")
    extras = {r["id"]: f"🎯 {r['match_pct']}% match · {r['reason']}" for r in recs.to_dict("records")}
    product_grid(recs, "sel_reco", "reco", extras=extras)
