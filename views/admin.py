"""Administrator dashboard pages."""
import io
import zipfile
from datetime import datetime

import pandas as pd
import plotly.express as px
import streamlit as st

import auction as A
import auth
import charts
import ml
from components import product_detail
from config import APP_TITLE, CURRENCY
from ui import flash, require_role, show_flash
from utils import money

MONEY_COL = st.column_config.NumberColumn(format=f"{CURRENCY}%.2f")


def overview_page():
    require_role("admin")
    st.title("🛡️ Admin Overview")
    s = A.platform_stats()
    c = st.columns(4)
    c[0].metric("Buyers", s["buyers"])
    c[1].metric("Sellers", s["sellers"])
    c[2].metric("Live auctions", s["live"], help=f"{s['upcoming']} upcoming")
    c[3].metric("Total bids", s["bids"])
    c = st.columns(4)
    c[0].metric("Products listed", s["products"])
    c[1].metric("Auctions closed", s["closed"])
    c[2].metric("Items sold", s["sold"])
    c[3].metric("Sales value", money(s["sales_value"]))
    prods, bids, winners = A.list_products(status="all"), A.all_bids(), A.all_winners()
    l, r = st.columns(2)
    l.plotly_chart(charts.status_pie(prods), key="ov_status")
    r.plotly_chart(charts.bids_per_day(bids), key="ov_bids")
    l, r = st.columns(2)
    l.plotly_chart(charts.sales_by_category(winners), key="ov_sales")
    top = bids.groupby("seller").size().reset_index(name="bids").sort_values("bids").tail(8)
    r.plotly_chart(charts.top_bar(top, "seller", "bids", "Bids received per seller"), key="ov_sellers")
    fraud = ml.detect_suspicious_bidding()
    high = fraud[fraud["risk_level"] == "High"]["bidder"].nunique() if len(fraud) else 0
    if high:
        st.warning(f"⚠️ {high} bidder(s) flagged HIGH risk by the AI fraud detector - see **Fraud Detection**.")


def users_page():
    require_role("admin")
    admin = st.session_state["user"]
    st.title("👥 Manage Buyers & Sellers")
    show_flash()
    users = A.all_users()
    c1, c2 = st.columns([1, 2])
    role = c1.selectbox("Role", ["all", "buyer", "seller", "admin"])
    q = c2.text_input("Search username / email")
    view = users if role == "all" else users[users["role"] == role]
    if q:
        view = view[view["username"].str.contains(q, case=False) | view["email"].str.contains(q, case=False)]
    show = view.assign(is_active=view["is_active"].map({1: "Active", 0: "Deactivated"}))
    st.dataframe(show, hide_index=True)
    st.subheader("Activate / deactivate an account")
    manageable = users[(users["role"] != "admin") & (users["id"] != admin["id"])]
    if manageable.empty:
        return
    opts = {f"{r.username} ({r.role}) - {'active' if r.is_active else 'deactivated'}": int(r.id)
            for r in manageable.itertuples()}
    label = st.selectbox("Account", list(opts))
    uid = opts[label]
    row = users[users["id"] == uid].iloc[0]
    if row["is_active"]:
        if st.button("🚫 Deactivate account", type="primary"):
            auth.set_user_active(uid, False)
            flash("success", f"{row['username']} was deactivated and can no longer log in.")
            st.rerun()
    elif st.button("✅ Re-activate account", type="primary"):
        auth.set_user_active(uid, True)
        flash("success", f"{row['username']} was re-activated.")
        st.rerun()


def auctions_page():
    require_role("admin")
    admin = st.session_state["user"]
    st.title("📦 Products & Auctions")
    sel = st.session_state.get("sel_admin")
    if sel:
        product_detail(sel, "sel_admin")
        return
    show_flash()
    c1, c2 = st.columns([1, 2])
    status = c1.selectbox("Status", ["all", "active", "scheduled", "closed", "cancelled"])
    search = c2.text_input("Search title / category")
    df = A.list_products(search, status=status, sort="Newly listed")
    st.dataframe(df[["id", "title", "seller", "category", "status", "starting_price", "current_price",
                     "bid_count", "bidders", "start_time", "end_time"]], hide_index=True,
                 column_config={"starting_price": MONEY_COL, "current_price": MONEY_COL})
    if df.empty:
        return
    opts = {f"#{r.id} - {r.title}": int(r.id) for r in df.itertuples()}
    pid = opts[st.selectbox("Select an auction", list(opts))]
    a, b = st.columns(2)
    if a.button("Open auction details"):
        st.session_state["sel_admin"] = pid
        st.rerun()
    p = A.get_product(pid)
    if b.button("Cancel this auction", disabled=p["status"] not in ("active", "scheduled")):
        try:
            A.cancel_product(pid, admin["id"], is_admin=True)
            flash("success", "Auction cancelled.")
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))


def bidding_page():
    require_role("admin")
    st.title("🔨 Bidding Activity")
    bids = A.all_bids()
    if bids.empty:
        st.info("No bids yet.")
        return
    c1, c2, c3 = st.columns(3)
    who = c1.selectbox("Bidder", ["All"] + sorted(bids["bidder"].unique()))
    item = c2.selectbox("Item", ["All"] + sorted(bids["title"].unique()))
    cat = c3.selectbox("Category", ["All"] + sorted(bids["category"].unique()))
    v = bids
    if who != "All":
        v = v[v["bidder"] == who]
    if item != "All":
        v = v[v["title"] == item]
    if cat != "All":
        v = v[v["category"] == cat]
    k = st.columns(4)
    k[0].metric("Bids", len(v))
    k[1].metric("Bidders", v["bidder"].nunique())
    k[2].metric("Items", v["title"].nunique())
    k[3].metric("Highest bid", money(v["amount"].max() if len(v) else 0))
    l, r = st.columns(2)
    l.plotly_chart(charts.bids_per_day(v), key="ba_day")
    r.plotly_chart(charts.bids_by_hour(v), key="ba_hour")
    l, r = st.columns(2)
    tb = v.groupby("bidder").size().reset_index(name="bids").sort_values("bids").tail(8)
    l.plotly_chart(charts.top_bar(tb, "bidder", "bids", "Most active bidders"), key="ba_top")
    ti = v.groupby("title").size().reset_index(name="bids").sort_values("bids").tail(8)
    r.plotly_chart(charts.top_bar(ti, "title", "bids", "Most contested items"), key="ba_items")
    st.dataframe(v.drop(columns=["product_id"]), hide_index=True, column_config={"amount": MONEY_COL})


def fraud_page():
    require_role("admin")
    st.title("🕵️ Suspicious Bidding Detection")
    show_flash()
    st.caption("Each bidder/auction pair is scored 0-100 by explainable rules (rapid-fire bidding, bid dominance, "
               "seller-affinity, sniping, sudden jumps) plus an IsolationForest anomaly score.")
    fraud = ml.detect_suspicious_bidding()
    if fraud.empty:
        st.info("No bidding data to analyse yet.")
        return
    k = st.columns(3)
    k[0].metric("High risk pairs", int((fraud["risk_level"] == "High").sum()))
    k[1].metric("Medium risk pairs", int((fraud["risk_level"] == "Medium").sum()))
    k[2].metric("Bidders analysed", fraud["bidder"].nunique())
    level = st.multiselect("Risk level", ["High", "Medium", "Low"], default=["High", "Medium"])
    view = fraud[fraud["risk_level"].isin(level)]
    l, r = st.columns([1.6, 1])
    with l:
        st.dataframe(view.drop(columns=["bidder_id", "product_id"]), hide_index=True, column_config={
            "risk_score": st.column_config.ProgressColumn("Risk", min_value=0, max_value=100, format="%.0f"),
            "bid_share": st.column_config.NumberColumn(format="%.2f"),
            "seller_affinity": st.column_config.NumberColumn(format="%.2f"),
            "max_jump": st.column_config.NumberColumn(format="%.2f")})
    r.plotly_chart(charts.risk_bar(fraud), key="fraud_bar")
    st.subheader("Take action")
    flagged = fraud[fraud["risk_level"] == "High"].groupby(["bidder_id", "bidder"], as_index=False)["risk_score"].max()
    if flagged.empty:
        st.success("No high-risk bidders at the moment.")
        return
    opts = {f"{r.bidder} (max risk {r.risk_score:.0f})": int(r.bidder_id) for r in flagged.itertuples()}
    label = st.selectbox("High-risk bidder", list(opts))
    uid = opts[label]
    st.write(fraud[fraud["bidder_id"] == uid].sort_values("risk_score", ascending=False)
             .head(3)[["title", "reasons"]].to_dict("records"))
    if st.button("🚫 Suspend this account", type="primary"):
        auth.set_user_active(uid, False)
        flash("success", "Account suspended. It can be re-activated from Manage Users.")
        st.rerun()


def reports_page():
    require_role("admin")
    st.title("📑 Auction Reports")
    prods, bids, winners, users = A.list_products(status="all"), A.all_bids(), A.all_winners(), A.all_users()
    c1, c2 = st.columns(2)
    dmin = pd.to_datetime(prods["created_at"]).min().date() if len(prods) else datetime.now().date()
    start = c1.date_input("From", dmin)
    end = c2.date_input("To", datetime.now().date())
    prods = prods[(pd.to_datetime(prods["created_at"]).dt.date >= start) & (pd.to_datetime(prods["created_at"]).dt.date <= end)]
    bids = bids[(pd.to_datetime(bids["created_at"]).dt.date >= start) & (pd.to_datetime(bids["created_at"]).dt.date <= end)]
    winners = winners[(pd.to_datetime(winners["declared_at"]).dt.date >= start) & (pd.to_datetime(winners["declared_at"]).dt.date <= end)]
    closed = prods[prods["status"] == "closed"]
    unsold = int((closed["bid_count"] == 0).sum()) if len(closed) else 0
    k = st.columns(5)
    k[0].metric("Auctions listed", len(prods))
    k[1].metric("Closed", len(closed), help=f"{unsold} ended without bids")
    k[2].metric("Sold", len(winners))
    k[3].metric("Sales value", money(winners["winning_amount"].sum() if len(winners) else 0))
    k[4].metric("Sell-through", f"{len(winners) / len(closed):.0%}" if len(closed) else "n/a")
    l, r = st.columns(2)
    l.plotly_chart(charts.sales_by_category(winners), key="rp_cat")
    if len(winners):
        ts = winners.groupby("seller", as_index=False)["winning_amount"].sum().sort_values("winning_amount")
        r.plotly_chart(charts.top_bar(ts, "seller", "winning_amount", "Sales by seller"), key="rp_seller")
    st.subheader("Winners")
    st.dataframe(winners, hide_index=True, column_config={"starting_price": MONEY_COL, "winning_amount": MONEY_COL})

    tables = {"auctions.csv": prods, "bids.csv": bids, "winners.csv": winners, "users.csv": users}
    summary = (f"{APP_TITLE} - Auction report ({start} to {end})\n{'=' * 52}\n"
               f"Auctions listed : {len(prods)}\nAuctions closed : {len(closed)}\n"
               f"Items sold      : {len(winners)}\nUnsold (no bids): {unsold}\nTotal bids      : {len(bids)}\n"
               f"Sales value     : {money(winners['winning_amount'].sum() if len(winners) else 0)}\n"
               f"Generated on    : {datetime.now():%Y-%m-%d %H:%M:%S}\n")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("summary.txt", summary)
        for name, df in tables.items():
            z.writestr(name, df.to_csv(index=False))
    st.subheader("Download")
    a, b, c = st.columns(3)
    a.download_button("⬇️ Full report (ZIP)", buf.getvalue(), "auction_report.zip", "application/zip", type="primary")
    b.download_button("⬇️ Summary (TXT)", summary, "auction_summary.txt", "text/plain")
    c.download_button("⬇️ Winners (CSV)", winners.to_csv(index=False), "winners.csv", "text/csv")
