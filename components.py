"""Product detail page shared by buyers, sellers and admins."""
from datetime import datetime

import pandas as pd
import streamlit as st

import auction as A
import charts
import ml
from config import CURRENCY
from ui import current_user, flash, get_image, show_flash, status_badge, badge
from utils import esc, mask_name, money, parse_dt, time_left_text


def _display_bids(hist: pd.DataFrame, user) -> pd.DataFrame:
    h = hist.copy()
    privileged = user and user["role"] in ("seller", "admin")

    def name(row):
        if user and row["bidder_id"] == user["id"]:
            return "You"
        return row["bidder"] if privileged else mask_name(row["bidder"])
    h["bidder"] = h.apply(name, axis=1)
    return h


def product_detail(pid: int, state_key: str):
    user = current_user()
    p = A.get_product(pid)
    if not p:
        st.error("Product not found.")
        st.session_state.pop(state_key, None)
        return
    if st.button("← Back to listings", key=f"back_{state_key}"):
        st.session_state.pop(state_key, None)
        st.rerun()
    show_flash()

    left, right = st.columns([1, 1.25], gap="large")
    with left:
        st.image(get_image(p))
    with right:
        st.markdown(f"<h2 style='margin:0'>{esc(p['title'])}</h2>"
                    f"<div style='margin:.4rem 0'>{status_badge(p['status'])}{badge(p['category'])}"
                    f"{badge(p['item_condition'], 'cond')}</div>", unsafe_allow_html=True)
        st.write(p["description"])
        st.caption(f"Sold by **{p['seller']}**  ·  Auction ends {p['end_time']}")
        c1, c2, c3 = st.columns(3)
        c1.metric("Current bid" if p["bid_count"] else "Starting price", money(p["current_price"]))
        c2.metric("Bids", int(p["bid_count"]), help=f"{int(p['bidders'])} bidder(s)")
        c3.metric("Time left", time_left_text(p["end_time"]) if p["status"] == "active"
                  else ("Not started" if p["status"] == "scheduled" else "Ended"))
        if p["status"] == "active":
            total = (parse_dt(p["end_time"]) - parse_dt(p["start_time"])).total_seconds()
            done = (datetime.now() - parse_dt(p["start_time"])).total_seconds()
            st.progress(min(max(done / total, 0), 1.0) if total > 0 else 1.0, text="Auction progress")

        if p["status"] in ("active", "scheduled"):
            try:
                est = ml.predict_for_product(p)
                st.markdown(
                    f"<div class='ai-box'>🤖 <b>AI price forecast</b><br>Expected final price "
                    f"<b>{money(est['predicted'])}</b> (likely range {money(est['low'])} - {money(est['high'])})"
                    f"</div>", unsafe_allow_html=True)
            except Exception:  # never break the page because of the ML helper
                pass
        _bid_panel(p, user)

    hist = A.bid_history(pid)
    t1, t2 = st.tabs(["📜 Bid history", "📈 Price movement"])
    with t1:
        if hist.empty:
            st.info("No bids yet - be the first!")
        else:
            show = _display_bids(hist, user).sort_values("id", ascending=False)
            show["amount"] = show["amount"].map(money)
            st.dataframe(show[["bidder", "amount", "created_at"]].rename(
                columns={"bidder": "Bidder", "amount": "Bid", "created_at": "Time"}), hide_index=True)
    with t2:
        st.plotly_chart(charts.bid_timeline(hist), key=f"chart_{pid}")
    if st.button("🔄 Refresh", key=f"refresh_{pid}"):
        st.rerun()


def _bid_panel(p: dict, user):
    st.markdown("---")
    status = p["status"]
    if status == "closed":
        w = A.get_winner(p["id"])
        if w:
            who = "You 🎉" if user and w["user_id"] == user["id"] else \
                (w["username"] if user and user["role"] == "admin" else mask_name(w["username"]))
            st.markdown(f"<div class='win-box'>🏆 <b>Winner: {esc(who)}</b> with a bid of "
                        f"<b>{money(w['winning_amount'])}</b></div>", unsafe_allow_html=True)
        else:
            st.info("This auction ended without any bids.")
        return
    if status == "cancelled":
        st.warning("This auction was cancelled.")
        return
    if status == "scheduled":
        st.info(f"This auction starts on {p['start_time']}.")
        return
    if not user:
        st.info("Please log in with a buyer account to place bids.")
        return
    if user["role"] != "buyer":
        st.info("Bidding is available to buyer accounts only (you are viewing as "
                f"{user['role']}).")
        return
    top = A.bid_history(p["id"])
    if not top.empty and top.iloc[-1]["bidder_id"] == user["id"]:
        st.success("🟢 You are currently the highest bidder.")
        return
    min_bid = A.min_next_bid(p)
    st.markdown(f"**Place your bid** &nbsp; <span class='muted'>minimum {money(min_bid)} "
                f"(increment {money(p['min_increment'])})</span>", unsafe_allow_html=True)
    c1, c2 = st.columns([2, 1])
    amount = c1.number_input(f"Your bid ({CURRENCY})", min_value=float(min_bid), value=float(min_bid),
                             step=float(p["min_increment"]), format="%.2f", label_visibility="collapsed",
                             key=f"amt_{p['id']}_{int(min_bid * 100)}")
    if c2.button("🔨 Place bid", type="primary", key=f"bid_{p['id']}"):
        ok, msg = A.place_bid(p["id"], user["id"], amount)
        flash("success" if ok else "error", msg)
        st.rerun()
