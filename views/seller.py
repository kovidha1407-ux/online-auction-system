"""Seller dashboard pages."""
from datetime import datetime, time, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

import auction as A
import charts
import ml
from components import product_detail
from config import CATEGORIES, CONDITIONS, CURRENCY
from ui import flash, show_flash, require_role
from utils import money

DURATIONS = {"Custom end date": None, "5 minutes (demo)": timedelta(minutes=5),
             "1 hour": timedelta(hours=1), "1 day": timedelta(days=1),
             "3 days": timedelta(days=3), "7 days": timedelta(days=7)}


def dashboard_page():
    user = require_role("seller")
    st.title("📊 Seller Dashboard")
    prods = A.list_products(status="all", seller_id=user["id"], sort="Newly listed")
    bids = A.seller_bids(user["id"])
    sales = A.seller_sales(user["id"])
    c = st.columns(5)
    c[0].metric("Listings", len(prods))
    c[1].metric("Live now", int((prods["status"] == "active").sum()) if len(prods) else 0)
    c[2].metric("Bids received", len(bids))
    c[3].metric("Items sold", len(sales))
    c[4].metric("Revenue", money(sales["winning_amount"].sum() if len(sales) else 0))
    if prods.empty:
        st.info("You have no listings yet. Use **Add Product** to create your first auction.")
        return
    l, r = st.columns(2)
    with l:
        d = prods.sort_values("bid_count", ascending=False).head(10)
        fig = px.bar(d, x="bid_count", y="title", orientation="h", title="Bids per listing",
                     labels={"bid_count": "Bids", "title": ""})
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(charts._style(fig), key="seller_bids_bar")
    with r:
        st.plotly_chart(charts.status_pie(prods), key="seller_status")
    l, r = st.columns(2)
    with l:
        st.plotly_chart(charts.bids_per_day(bids), key="seller_bids_day")
    with r:
        live = prods[prods["status"] == "active"]
        if live.empty:
            st.plotly_chart(charts.empty_fig("No live auctions"), key="seller_ai_empty")
        else:
            rows = []
            for p in live.to_dict("records"):
                try:
                    rows.append({"title": p["title"], "Current": p["current_price"],
                                 "AI forecast": ml.predict_for_product(p)["predicted"]})
                except Exception:
                    continue
            if rows:
                d = pd.DataFrame(rows).melt(id_vars="title", var_name="type", value_name="amount")
                fig = px.bar(d, x="title", y="amount", color="type", barmode="group",
                             title="Current price vs AI-forecast final price", labels={"title": "", "amount": CURRENCY})
                st.plotly_chart(charts._style(fig), key="seller_forecast")


def add_product_page():
    user = require_role("seller")
    st.title("➕ List a New Item")
    show_flash()
    c1, c2 = st.columns([1.4, 1], gap="large")
    with c1:
        title = st.text_input("Title *", max_chars=100)
        a, b = st.columns(2)
        category = a.selectbox("Category *", CATEGORIES)
        condition = b.selectbox("Condition *", CONDITIONS)
        description = st.text_area("Description *", height=140, max_chars=2000,
                                   placeholder="Describe the item, its age, defects, what is included...")
        a, b = st.columns(2)
        start_price = a.number_input(f"Starting price ({CURRENCY}) *", min_value=1.0, value=1000.0, step=100.0)
        increment = b.number_input(f"Minimum bid increment ({CURRENCY}) *", min_value=1.0, value=50.0, step=10.0)
        start_mode = st.radio("Auction start", ["Start immediately", "Schedule for later"], horizontal=True)
        start_dt = datetime.now()
        if start_mode == "Schedule for later":
            a, b = st.columns(2)
            sd = a.date_input("Start date", datetime.now().date())
            stime = b.time_input("Start time", (datetime.now() + timedelta(hours=1)).time().replace(second=0, microsecond=0))
            start_dt = datetime.combine(sd, stime)
        preset = st.selectbox("Duration", list(DURATIONS), index=4)
        if DURATIONS[preset] is None:
            a, b = st.columns(2)
            ed = a.date_input("End date", (start_dt + timedelta(days=3)).date())
            etime = b.time_input("End time", time(18, 0))
            end_dt = datetime.combine(ed, etime)
        else:
            end_dt = start_dt + DURATIONS[preset]
        st.caption(f"Auction will run until **{end_dt:%d %b %Y, %I:%M %p}**")
        image = st.file_uploader("Product image (JPG/PNG, max 5 MB)", type=["jpg", "jpeg", "png", "webp"])
    with c2:
        if image is not None:
            st.image(image, caption="Preview")
        hours = max((end_dt - start_dt).total_seconds() / 3600, 0.1)
        try:
            est = ml.predict_final_price(category, condition, start_price, hours)
            st.markdown(f"<div class='ai-box'>🤖 <b>AI price estimate</b><br>With these settings, similar items "
                        f"typically sell for about <b>{money(est['predicted'])}</b> "
                        f"(range {money(est['low'])} - {money(est['high'])}).<br>"
                        f"<small>Try a lower starting price to attract more bidders.</small></div>",
                        unsafe_allow_html=True)
        except Exception:
            st.caption("AI estimate unavailable.")
    if st.button("🚀 Publish auction", type="primary"):
        try:
            pid = A.create_product(user["id"], title, description, category, condition, start_price,
                                   increment, start_dt, end_dt, image)
            flash("success", f"Your auction was created (ID #{pid}). Find it under **My Products**.")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))


def my_products_page():
    user = require_role("seller")
    st.title("📦 My Products")
    sel = st.session_state.get("sel_seller")
    if sel:
        product_detail(sel, "sel_seller")
        return
    show_flash()
    df = A.list_products(status="all", seller_id=user["id"], sort="Newly listed")
    if df.empty:
        st.info("You haven't listed anything yet.")
        return
    f = st.segmented_control("Show", ["all", "active", "scheduled", "closed", "cancelled"], default="all")
    view = df if f in (None, "all") else df[df["status"] == f]
    st.dataframe(view[["id", "title", "category", "status", "starting_price", "current_price", "bid_count", "end_time"]]
                 .rename(columns={"id": "ID", "title": "Item", "category": "Category", "status": "Status",
                                  "starting_price": "Start", "current_price": "Current", "bid_count": "Bids",
                                  "end_time": "Ends"}), hide_index=True,
                 column_config={"Start": st.column_config.NumberColumn(format=f"{CURRENCY}%.2f"),
                                "Current": st.column_config.NumberColumn(format=f"{CURRENCY}%.2f")})
    st.subheader("Manage a listing")
    options = {f"#{r['id']} - {r['title']} ({r['status']})": int(r["id"]) for r in df.to_dict("records")}
    pid = options[st.selectbox("Select listing", list(options))]
    p = A.get_product(pid)
    t1, t2, t3 = st.tabs(["👁 View", "✏️ Edit / extend", "🗑 Cancel / delete"])
    with t1:
        if st.button("Open full auction page"):
            st.session_state["sel_seller"] = pid
            st.rerun()
    with t2:
        if p["status"] in ("active", "scheduled"):
            with st.form(f"edit_{pid}"):
                nt = st.text_input("Title", p["title"])
                a, b = st.columns(2)
                nc = a.selectbox("Category", CATEGORIES, index=CATEGORIES.index(p["category"]))
                nd = b.selectbox("Condition", CONDITIONS, index=CONDITIONS.index(p["item_condition"]))
                ndesc = st.text_area("Description", p["description"], height=120)
                if st.form_submit_button("Save changes"):
                    try:
                        A.update_product_details(pid, user["id"], nt, ndesc, nc, nd)
                        flash("success", "Listing updated.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
            st.markdown("**Extend the auction**")
            cur_end = datetime.strptime(p["end_time"], "%Y-%m-%d %H:%M:%S")
            a, b = st.columns(2)
            new_d = a.date_input("New end date", cur_end.date(), key=f"ned_{pid}")
            new_t = b.time_input("New end time", cur_end.time(), key=f"net_{pid}")
            if st.button("Extend auction"):
                try:
                    A.extend_auction(pid, user["id"], datetime.combine(new_d, new_t))
                    flash("success", "Auction extended.")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
        else:
            st.info("Only live or upcoming listings can be edited.")
    with t3:
        a, b = st.columns(2)
        if a.button("Cancel auction", disabled=p["status"] not in ("active", "scheduled")):
            try:
                A.cancel_product(pid, user["id"])
                flash("success", "Auction cancelled.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        if b.button("Delete listing", disabled=p["bid_count"] > 0):
            try:
                A.delete_product(pid, user["id"])
                flash("success", "Listing deleted.")
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        st.caption("Auctions that already have bids can't be cancelled or deleted by sellers.")


def received_bids_page():
    user = require_role("seller")
    st.title("💰 Received Bids")
    bids = A.seller_bids(user["id"])
    if bids.empty:
        st.info("No bids received yet.")
        return
    titles = ["All items"] + sorted(bids["title"].unique())
    choice = st.selectbox("Filter by item", titles)
    view = bids if choice == "All items" else bids[bids["title"] == choice]
    c = st.columns(3)
    c[0].metric("Bids", len(view))
    c[1].metric("Unique bidders", view["bidder"].nunique())
    c[2].metric("Highest bid", money(view["amount"].max()))
    st.dataframe(view[["created_at", "title", "bidder", "amount", "status"]].rename(
        columns={"created_at": "Time", "title": "Item", "bidder": "Bidder", "amount": "Bid", "status": "Status"}),
        hide_index=True, column_config={"Bid": st.column_config.NumberColumn(format=f"{CURRENCY}%.2f")})
    if choice != "All items":
        st.plotly_chart(charts.bid_timeline(view.sort_values("created_at"), "Bids over time"), key="recv_tl")
